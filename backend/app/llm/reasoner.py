"""Reasoner: one method per cognitive step. Each has a live path (LangChain chat model via the gateway) and a
simulated twin with the same contract. Graph nodes only ever talk to this module."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.config import get_settings
from app.harness.specs import AGENTS
from app.llm import simulated as sim
from app.llm.gateway import gateway, resolve, resolve_checker
from app.llm.schemas import Critique, JudgeScore, Plan, StepCheck, StepDecision, ToolCall
from app.tools.registry import ToolSpec


def _model_for(agent: str) -> str:
    s = get_settings()
    return getattr(s, f"{AGENTS[agent].model_key}_model")


def _tools_for_model(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    """Explicit function specs. The registry name is authoritative: the args model's own JSON-schema `title`
    (e.g. "KbArgs") must never leak into the tool name the model sees."""
    out = []
    for t in tools:
        params = t.args.model_json_schema()
        params.pop("title", None)
        out.append({"type": "function", "function": {"name": t.name, "description": t.description, "parameters": params}})
    return out


async def plan(run_id: str, mission: str, context: str, feedback: list[str], iteration: int) -> Plan:
    r = resolve(_model_for("planner"))
    msgs: list[BaseMessage] = [SystemMessage(AGENTS["planner"].system_prompt()),
                               HumanMessage(f"{context}\n\n<mission>{mission}</mission>\n<iteration>{iteration}</iteration>"
                                            + (f"\n<critic_gaps>{json.dumps(feedback)}</critic_gaps>" if feedback else ""))]

    async def live() -> Any:
        return await gateway.chat_model(r.model).with_structured_output(Plan, include_raw=True).ainvoke(msgs)

    def fake() -> tuple[Any, str, list]:
        p = sim.plan(mission, feedback, iteration)
        return {"parsed": p}, p.model_dump_json(), []

    out = await gateway.invoke(run_id=run_id, agent="planner", purpose="plan", resolved=r, messages=msgs, live_call=live, simulated_call=fake)
    return out["parsed"]


async def step(run_id: str, agent: str, messages: list[BaseMessage], tools: list[ToolSpec], *,
               objective: str, mission: str, history: list[dict[str, Any]], step_no: int) -> tuple[StepDecision, AIMessage]:
    r = resolve(_model_for(agent))

    async def live() -> Any:
        model = gateway.chat_model(r.model)
        return await (model.bind_tools(_tools_for_model(tools)) if tools else model).ainvoke(messages)

    def fake() -> tuple[Any, str, list]:
        d = sim.step(agent, objective, mission, history, step_no)
        return d, d.final or d.thought, [{"name": c.name, "args": c.args} for c in d.tool_calls]

    out = await gateway.invoke(run_id=run_id, agent=agent, purpose="step", resolved=r, messages=messages, live_call=live, simulated_call=fake)
    if isinstance(out, StepDecision):
        ai = AIMessage(content=out.final or out.thought,
                       tool_calls=[{"id": c.id, "name": c.name, "args": c.args, "type": "tool_call"} for c in out.tool_calls])
        return out, ai
    raw: AIMessage = out
    text = raw.content if isinstance(raw.content, str) else " ".join(
        b.get("text", "") for b in raw.content if isinstance(b, dict) and b.get("type") == "text").strip()
    calls = [ToolCall(id=tc["id"] or f"c{i}", name=tc["name"], args=tc["args"]) for i, tc in enumerate(raw.tool_calls)]
    # Keep only text + tool calls in the scratchpad. Provider "thinking" blocks are signed against the exact prompt prefix;
    # the context builder re-renders that prefix every step, so replaying them is rejected (and they'd waste context).
    ai = AIMessage(content=text, tool_calls=[{"id": c.id, "name": c.name, "args": c.args, "type": "tool_call"} for c in calls])
    return StepDecision(thought=text if calls else "", tool_calls=calls, final=None if calls else text), ai


async def check(run_id: str, agent: str, objective: str, tool: str, args: dict[str, Any], result: str, ok: bool) -> tuple[StepCheck, str]:
    """Cross-vendor step verification. Returns the check and the checker's model id."""
    r = resolve_checker()
    msgs: list[BaseMessage] = [
        SystemMessage("You are an independent reviewer from a different AI vendor than the agent you review. "
                      "Judge ONE step: was the tool call appropriate for the objective, and can its result be trusted? "
                      "Flag 'concern' for unsupported, empty, failed or untrusted results; 'reject' for unsafe or clearly wrong steps."),
        HumanMessage(f"<agent>{agent}</agent>\n<objective>{objective}</objective>\n<tool>{tool}</tool>\n"
                     f"<args>{json.dumps(args)[:1500]}</args>\n<ok>{ok}</ok>\n<result>{result[:3000]}</result>"),
    ]

    async def live() -> Any:
        return await gateway.chat_model(r.model).with_structured_output(StepCheck, include_raw=True).ainvoke(msgs)

    def fake() -> tuple[Any, str, list]:
        c = sim.check(agent, tool, args, result, ok)
        return {"parsed": c}, c.model_dump_json(), []

    out = await gateway.invoke(run_id=run_id, agent="checker", purpose="check", resolved=r, messages=msgs, live_call=live, simulated_call=fake)
    return out["parsed"], r.model + (f" ({r.note})" if r.note else "")


async def critique(run_id: str, mission: str, findings: list[dict[str, Any]], checks: list[dict[str, Any]]) -> Critique:
    r = resolve(_model_for("critic"))
    concerns = [c for c in checks if c["verdict"] != "ok"]
    msgs: list[BaseMessage] = [SystemMessage(AGENTS["critic"].system_prompt()),
                               HumanMessage(f"<mission>{mission}</mission>\n<findings>{json.dumps(findings, indent=1)[:9000]}</findings>\n"
                                            f"<step_concerns>{json.dumps(concerns)[:2000]}</step_concerns>")]

    async def live() -> Any:
        return await gateway.chat_model(r.model).with_structured_output(Critique, include_raw=True).ainvoke(msgs)

    def fake() -> tuple[Any, str, list]:
        c = sim.critique(findings)
        return {"parsed": c}, c.model_dump_json(), []

    out = await gateway.invoke(run_id=run_id, agent="critic", purpose="critique", resolved=r, messages=msgs, live_call=live, simulated_call=fake)
    return out["parsed"]


async def synthesize(run_id: str, mission: str, findings: list[dict[str, Any]], proposals: list[dict[str, Any]]) -> AsyncIterator[str]:
    r = resolve(_model_for("synthesizer"))
    msgs: list[BaseMessage] = [SystemMessage(AGENTS["synthesizer"].system_prompt()),
                               HumanMessage(f"<mission>{mission}</mission>\n<findings>{json.dumps(findings, indent=1)[:12000]}</findings>\n"
                                            f"<staged_actions>{json.dumps(proposals)}</staged_actions>")]
    async for piece in gateway.stream(run_id=run_id, agent="synthesizer", resolved=r, messages=msgs,
                                      simulated_text=lambda: sim.synthesize(mission, findings, proposals)):
        yield piece


async def judge(run_id: str, question: str, answer: str, rubric: str, must_include: list[str]) -> JudgeScore:
    r = resolve(get_settings().judge_model)
    msgs: list[BaseMessage] = [SystemMessage("Grade the answer against the rubric. 1.0 = fully correct and grounded; 0 = wrong. Be strict."),
                               HumanMessage(f"<question>{question}</question>\n<rubric>{rubric}</rubric>\n<answer>{answer[:8000]}</answer>")]

    async def live() -> Any:
        return await gateway.chat_model(r.model).with_structured_output(JudgeScore, include_raw=True).ainvoke(msgs)

    def fake() -> tuple[Any, str, list]:
        j = sim.judge(answer, must_include)
        return {"parsed": j}, j.model_dump_json(), []

    out = await gateway.invoke(run_id=run_id, agent="judge", purpose="judge", resolved=r, messages=msgs, live_call=live, simulated_call=fake)
    return out["parsed"]
