"""Graph nodes. Each node is small, traced, timed and emits events for the cockpit."""
from __future__ import annotations

import functools
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.config import get_stream_writer
from langgraph.store.base import BaseStore
from langgraph.types import Send, interrupt

from app.config import get_settings
from app.graph.state import RunState, WorkerInput
from app.harness.context import ContextBuilder, trim_scratchpad
from app.harness.specs import AGENTS, HARNESS_VERSION
from app.llm import reasoner
from app.llm.gateway import BudgetExceeded, ledger
from app.llm.schemas import StepCheck
from app.memory import longterm
from app.observability.metrics import APPROVALS, GUARDRAIL_BLOCKS, NODE_LATENCY
from app.observability.tracing import span
from app.security.guardrails import check_input, check_output
from app.tools.registry import ToolContext, registry


def emit(event: dict[str, Any]) -> None:
    try:
        get_stream_writer()({"ts": time.time(), **event})
    except Exception:
        pass


def node(name: str) -> Callable[[Callable[..., Awaitable[dict]]], Callable[..., Awaitable[dict]]]:
    def deco(fn: Callable[..., Awaitable[dict]]) -> Callable[..., Awaitable[dict]]:
        @functools.wraps(fn)
        async def wrapper(state: Any, *args: Any, **kwargs: Any) -> dict:
            t0 = time.perf_counter()
            label = f"{name}:{state['task']['agent']}" if name == "worker" else name
            emit({"type": "node_start", "node": name, "label": label, "task": state.get("task", {}).get("id")})
            with span(f"node.{name}", kind="node", **{"graph.node": name}):
                try:
                    out = await fn(state, *args, **kwargs)
                finally:
                    NODE_LATENCY.labels(name).observe(time.perf_counter() - t0)
            emit({"type": "node_end", "node": name, "label": label, "task": state.get("task", {}).get("id"),
                  "ms": round((time.perf_counter() - t0) * 1000)})
            return out
        return wrapper
    return deco


# ------------------------------------------------------------------ 1. guardrails (input)

@node("guard_input")
async def guard_input(state: RunState) -> dict:
    g = check_input(state["mission"])
    for f in g.findings:
        GUARDRAIL_BLOCKS.labels("input", f.rule).inc()
    emit({"type": "guardrail", "stage": "input", **g.as_dict()})
    if not g.allowed:
        return {"guard": g.as_dict(), "status": "blocked",
                "report": "**Blocked by guardrails.** " + "; ".join(f.detail for f in g.findings if f.severity == "block")}
    return {"guard": g.as_dict(), "mission": g.text, "status": "running", "iteration": 1, "feedback": []}


def after_guard(state: RunState) -> str:
    return "end" if state.get("status") == "blocked" else "recall"


# ------------------------------------------------------------------ 2. memory (read)

@node("recall")
async def recall(state: RunState, *, store: BaseStore) -> dict:
    mems = await longterm.recall(store, state["principal"], state["mission"])
    emit({"type": "memory", "op": "recall", "items": mems})
    return {"memories": mems}


# ------------------------------------------------------------------ 3. planner (orchestrator)

def _tool_catalogue() -> str:
    return "\n".join(f"- {a.name}: {a.role} Tools: {', '.join(a.tools) or 'none'}" for a in AGENTS.values()
                     if a.name in ("researcher", "analyst", "strategist"))


@node("planner")
async def planner(state: RunState) -> dict:
    s = get_settings()
    it = state.get("iteration", 1)
    prior = "\n".join(f"[{f['agent']}] {f['summary'][:600]}" for f in state.get("findings", []))
    ctx, manifest = (ContextBuilder(s.context_token_budget)
                     .add("specialists", _tool_catalogue(), 90, pinned=True)
                     .add("long_term_memory", "\n".join(m["text"] for m in state.get("memories", [])), 60)
                     .add("work_done_so_far", prior, 70)
                     .build())
    emit({"type": "context", "agent": "planner", "manifest": manifest.as_dict()})
    p = await reasoner.plan(state["run_id"], state["mission"], ctx, state.get("feedback", []), it)
    tasks = p.tasks[: s.max_parallel_workers]
    plan = {"rationale": p.rationale, "iteration": it, "tasks": [t.model_dump() for t in tasks], "harness": HARNESS_VERSION}
    emit({"type": "plan", "plan": plan})
    return {"plan": plan}


def fan_out(state: RunState) -> list[Send]:
    return [Send("worker", WorkerInput(run_id=state["run_id"], mission=state["mission"], principal=state["principal"],
                                       role=state["role"], iteration=state.get("iteration", 1), memories=state.get("memories", []),
                                       task=t, prior=state.get("findings", [])))
            for t in state["plan"]["tasks"]]


# ------------------------------------------------------------------ 4. specialist worker (loop + tools + cross-vendor checks)

def _budget_used(run_id: str) -> float:
    """Fraction of the run's budget already spent: whichever of tokens or dollars is closer to its cap.
    Drives graceful wind-down (stop looping, stop tools, write up) instead of a hard failure."""
    s, t = get_settings(), ledger.totals(run_id)
    return max((t["input_tokens"] + t["output_tokens"]) / max(1, s.run_token_budget),
               t["cost_usd"] / max(1e-9, s.run_cost_budget_usd))


async def _check_step(run_id: str, agent: str, task: dict[str, Any], executed: list[tuple[Any, Any]]) -> dict[str, Any]:
    """One independent review per worker step, covering every tool call made in that step."""
    if len(executed) == 1:
        call, res = executed[0]
        name, args, output, ok = call.name, call.args, res.output, res.ok
    else:
        name = " + ".join(c.name for c, _ in executed)
        args = {"calls": [{"tool": c.name, "args": c.args} for c, _ in executed]}
        output = "\n\n".join(f"### {c.name}\n{r.output[:1500]}" for c, r in executed)
        ok = all(r.ok for _, r in executed)
    try:
        chk, checker_model = await reasoner.check(run_id, agent, task["objective"], name, args, output, ok)
    except BudgetExceeded:
        raise
    except Exception as exc:  # the reviewer is a safety net: if it is down, flag the step loudly, don't kill the run
        chk = StepCheck(verdict="concern", note=f"Independent check unavailable ({type(exc).__name__}); step is unverified.")
        checker_model = "unavailable"
    return {"agent": agent, "task": task["id"], "tool": name, "verdict": chk.verdict, "note": chk.note,
            "checker": checker_model, "worker": reasoner._model_for(agent)}


@node("worker")
async def worker(state: WorkerInput, *, store: BaseStore) -> dict:
    s = get_settings()
    task, agent = state["task"], state["task"]["agent"]
    spec = AGENTS[agent]
    tools = registry.subset(list(spec.tools))
    tctx = ToolContext(run_id=state["run_id"], principal=state["principal"], role=state["role"], store=store,
                       # task ids restart each re-plan, so later iterations are namespaced: proposal ids stay unique
                       # and an Apply/Discard decision can never hit two different staged actions.
                       id_prefix=f"{task['id']}." if state["iteration"] == 1 else f"i{state['iteration']}.{task['id']}.")
    ctx, manifest = (ContextBuilder(s.context_token_budget)
                     .add("mission", state["mission"], 100, pinned=True)
                     .add("your_task", f"{task['objective']}\nDone when: {task['success_criteria']}", 100, pinned=True)
                     .add("long_term_memory", "\n".join(m["text"] for m in state["memories"]), 50)
                     .add("other_agents_findings", "\n".join(f"[{f['agent']}] {f['summary'][:500]}" for f in state["prior"]), 40)
                     .build())
    emit({"type": "context", "agent": agent, "task": task["id"], "manifest": manifest.as_dict()})
    messages: list[BaseMessage] = [SystemMessage(spec.system_prompt()), HumanMessage(ctx)]
    history: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    final: str | None = None

    # Budget = tool calls (not model turns): frontier models fire several calls per turn, so counting turns lets a
    # single worker run dozens of tools. One extra turn is allowed for the agent to write its conclusion.
    tool_budget = min(spec.max_steps, s.max_worker_steps)
    used = 0
    for step_no in range(tool_budget + 1):
        if _budget_used(state["run_id"]) >= 0.7:
            final = "Stopped early: the run is close to its token budget. Partial evidence below."
            break
        try:
            decision, ai = await reasoner.step(state["run_id"], agent, trim_scratchpad(messages), tools,
                                               objective=task["objective"], mission=state["mission"], history=history, step_no=step_no)
        except BudgetExceeded as e:
            final = f"Stopped early: {e}. Partial evidence below."
            break
        messages.append(ai)
        emit({"type": "agent_step", "agent": agent, "task": task["id"], "step": step_no, "thought": decision.thought[:400],
              "tool_calls": [c.model_dump() for c in decision.tool_calls], "final": bool(decision.final)})
        if decision.final:
            final = decision.final
            break

        executed: list[tuple[Any, Any]] = []
        tool_msgs: list[ToolMessage] = []
        for call in decision.tool_calls:
            if used >= tool_budget:  # every tool_use needs a tool_result, so answer skipped calls explicitly
                tool_msgs.append(ToolMessage(content="Not run: tool budget for this task is used up. Conclude from the evidence you have.",
                                             tool_call_id=call.id, name=call.name))
                continue
            used += 1
            res = await registry.execute(call.name, call.args, tctx)
            emit({"type": "tool", "agent": agent, "task": task["id"], "call_id": call.id, "tool": call.name, "args": call.args,
                  **{k: v for k, v in res.as_dict().items() if k != "tool"}, "output": res.output[:1500]})
            executed.append((call, res))
            tool_msgs.append(ToolMessage(content=res.output, tool_call_id=call.id, name=call.name))
            history.append({"tool": call.name, "args": call.args, "result": res.output, "ok": res.ok})

        if s.cross_vendor_checks and executed:
            rec = await _check_step(state["run_id"], agent, task, executed)
            checks.append(rec)
            emit({"type": "check", **rec})
            if rec["verdict"] != "ok":  # feed the independent verdict back into the worker's own context
                last = next(m for m in reversed(tool_msgs) if m.tool_call_id == executed[-1][0].id)
                last.content = f"{last.content}\n\n[independent reviewer · {rec['verdict']}] {rec['note']}"
        messages.extend(tool_msgs)
        if used >= tool_budget:
            messages.append(HumanMessage("Tool budget reached. Write your conclusion now from the evidence above, without calling tools."))

    if final is None:
        final = "Step budget exhausted before a conclusion. Last evidence:\n" + "\n".join(
            f"- {h['tool']}: {h['result'][:200]}" for h in history[-3:])
    finding = {"agent": agent, "task": task["id"], "objective": task["objective"], "summary": final,
               "iteration": state["iteration"], "steps": len(history)}
    emit({"type": "finding", **finding})
    return {"findings": [finding], "checks": checks, "proposals": tctx.proposals}


# ------------------------------------------------------------------ 5. critic (evaluate -> loop or finish)

@node("critic")
async def critic(state: RunState) -> dict:
    current = state.get("findings", [])
    try:
        c = await reasoner.critique(state["run_id"], state["mission"], current, state.get("checks", []))
    except BudgetExceeded:  # out of budget: skip grading and let synthesize write up what was found
        rec = {"verdict": "pass", "grounding": 0.0, "coverage": 0.0, "actionability": 0.0, "score": 0.0,
               "gaps": [], "iteration": state.get("iteration", 1), "note": "skipped: run budget reached"}
        emit({"type": "critique", **rec})
        return {"critiques": [rec], "feedback": []}
    rec = {**c.model_dump(), "score": c.score, "iteration": state.get("iteration", 1)}
    emit({"type": "critique", **rec})
    return {"critiques": [rec], "feedback": c.gaps}


def after_critic(state: RunState) -> str:
    s = get_settings()
    last = state["critiques"][-1]
    if last["verdict"] == "pass" or last["score"] >= s.critic_pass_score and not last["gaps"]:
        return "synthesize"
    if state.get("iteration", 1) >= s.max_iterations:
        return "synthesize"
    if _budget_used(state["run_id"]) >= 0.45:  # another full iteration would not fit: finish with what we have
        return "synthesize"
    return "replan"


@node("replan")
async def replan(state: RunState) -> dict:
    it = state.get("iteration", 1) + 1
    emit({"type": "loop", "iteration": it, "reason": state.get("feedback", [])})
    return {"iteration": it}


# ------------------------------------------------------------------ 6. synthesize (streamed) + output guardrails

@node("synthesize")
async def synthesize(state: RunState) -> dict:
    parts: list[str] = []
    try:
        async for piece in reasoner.synthesize(state["run_id"], state["mission"], state.get("findings", []), state.get("proposals", [])):
            parts.append(piece)
            emit({"type": "token", "text": piece})
    except BudgetExceeded as e:
        parts.append(f"\n\n_Stopped: {e}._")
    g = check_output("".join(parts))
    for f in g.findings:
        GUARDRAIL_BLOCKS.labels("output", f.rule).inc()
    emit({"type": "guardrail", "stage": "output", **g.as_dict()})
    report = g.text if g.allowed else "**Answer withheld by output guardrails.**"
    return {"report": report, "status": "needs_review" if state.get("proposals") else "done"}


def after_synthesize(state: RunState) -> str:
    return "review" if state.get("proposals") else "remember"


# ------------------------------------------------------------------ 7. human review: Apply / Discard (human-in-the-loop)

@node("review")
async def review(state: RunState, *, store: BaseStore) -> dict:
    # interrupt() pauses the graph and checkpoints it; the API resumes it with the person's decisions.
    decision = interrupt({"type": "review", "proposals": state["proposals"], "report": state.get("report", "")})
    decisions: dict[str, str] = decision.get("decisions", {})
    applied = []
    tctx = ToolContext(run_id=state["run_id"], principal=state["principal"], role=state["role"], store=store)
    for p in state["proposals"]:
        verdict = decisions.get(p["id"], "discard")
        APPROVALS.labels(verdict).inc()
        if verdict == "apply":
            res = await registry.run_approved(p["tool"], p["args"], tctx)
            applied.append({"id": p["id"], "tool": p["tool"], "status": "applied" if res.ok else "failed", "result": res.output[:800]})
        else:
            applied.append({"id": p["id"], "tool": p["tool"], "status": "discarded"})
    emit({"type": "applied", "items": applied, "by": decision.get("by", "unknown"), "note": decision.get("note")})
    return {"applied": applied, "review": decision, "status": "done"}


# ------------------------------------------------------------------ 8. memory (write)

def _tldr(report: str) -> str:
    """The first prose paragraph after the TL;DR heading (or the first prose paragraph), as plain text for memory."""
    lines = [ln.strip() for ln in report.splitlines()]
    start = next((i + 1 for i, ln in enumerate(lines) if ("TL;DR" in ln or "In short" in ln) and len(ln) < 20), 0)
    para: list[str] = []
    for ln in lines[start:]:
        if ln.startswith(("#", "- ", "* ", "|", "1.")) or not ln:
            if para:
                break
            continue
        para.append(ln)
    prose = " ".join(para)
    prose = re.sub(r"\s*\[[\w.\-]+\.md\]|\s*\[sql\]", "", prose)  # drop citation markers
    return re.sub(r"[*_`#>]+", "", prose).strip()[:400]


@node("remember")
async def remember(state: RunState, *, store: BaseStore) -> dict:
    lessons = []
    crits = state.get("critiques", [])
    if len(crits) > 1 and crits[0]["gaps"]:
        lessons.append(("lesson", f"For missions like '{state['mission'][:80]}', the first pass missed: {'; '.join(crits[0]['gaps'])}. "
                                  "Plan for these from the start."))
    lessons.append(("insight", _tldr(state.get("report", ""))))
    saved = [await longterm.remember(store, state["principal"], t, k, state["run_id"]) for k, t in lessons if t]
    emit({"type": "memory", "op": "write", "items": [{"kind": k, "text": t} for k, t in lessons]})
    return {"status": "done"} if saved else {}
