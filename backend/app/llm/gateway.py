"""The model gateway: the only door to any LLM.

Every call (plan, step, check, critique, synthesis, judge) goes through `Gateway.invoke`, which
  * resolves the model and vendor (live, or a deterministic simulated twin when no key is configured),
  * records the full request and response, tokens, cost and latency in the run's ledger,
  * enforces the run's token and cost budgets *before* spending money,
  * emits a span with GenAI semantic attributes plus Prometheus metrics, and
  * streams a `model_call` event to the cockpit.
"""
from __future__ import annotations

import os
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from app.config import get_settings
from app.harness.context import est_tokens
from app.llm.pricing import cost
from app.observability.metrics import LLM_COST, LLM_TOKENS
from app.observability.tracing import span

VENDOR_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google_genai": "GOOGLE_API_KEY"}


class BudgetExceeded(RuntimeError):
    pass


def vendor_of(model: str) -> str:
    return model.split(":", 1)[0] if ":" in model else "unknown"


def has_key(model: str) -> bool:
    env = VENDOR_KEYS.get(vendor_of(model))
    return bool(env and os.getenv(env))


@dataclass
class Resolved:
    model: str            # "anthropic:claude-sonnet-5-5" or "simulated:anthropic:claude-sonnet-5-5"
    vendor: str
    live: bool
    note: str = ""


def resolve(role_model: str) -> Resolved:
    s = get_settings()
    if s.llm_mode == "simulated" or (s.llm_mode == "auto" and not has_key(role_model)):
        return Resolved(f"simulated:{role_model}", vendor_of(role_model), False, "no API key: deterministic simulated model")
    return Resolved(role_model, vendor_of(role_model), True)


def resolve_checker() -> Resolved:
    """Prefer a different vendor from the worker; degrade loudly (not silently) to same-vendor checking."""
    s = get_settings()
    worker = resolve(s.worker_model)
    checker = resolve(s.checker_model)
    if worker.live and not checker.live:
        return Resolved(worker.model, worker.vendor, True, "checker vendor key missing: same-vendor check (weaker)")
    if checker.vendor == worker.vendor:
        checker.note = (checker.note + "; " if checker.note else "") + "same vendor as worker"
    return checker


@dataclass
class ModelCall:
    id: str
    run_id: str
    agent: str
    purpose: str
    model: str
    vendor: str
    live: bool
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: float
    request: list[dict[str, Any]]
    response: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    ts: float = field(default_factory=time.time)

    def summary(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        d.pop("request")
        d["response"] = d["response"][:280]
        return d


class Ledger:
    """Per-run record of every model call: the source of truth for cost and for replaying conversations."""

    def __init__(self) -> None:
        self.calls: dict[str, list[ModelCall]] = defaultdict(list)

    def add(self, call: ModelCall) -> None:
        self.calls[call.run_id].append(call)

    def totals(self, run_id: str) -> dict[str, Any]:
        calls = self.calls.get(run_id, [])
        by_vendor: dict[str, float] = defaultdict(float)
        for c in calls:
            by_vendor[c.vendor] += c.cost_usd
        return {"calls": len(calls), "input_tokens": sum(c.input_tokens for c in calls),
                "output_tokens": sum(c.output_tokens for c in calls), "cost_usd": round(sum(c.cost_usd for c in calls), 5),
                "by_vendor": {k: round(v, 5) for k, v in by_vendor.items()}}

    def get(self, run_id: str, call_id: str) -> ModelCall | None:
        return next((c for c in self.calls.get(run_id, []) if c.id == call_id), None)


ledger = Ledger()


def _serialise(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        d: dict[str, Any] = {"role": m.type, "content": m.content if isinstance(m.content, str) else str(m.content)}
        if isinstance(m, AIMessage) and m.tool_calls:
            d["tool_calls"] = [{"name": t["name"], "args": t["args"]} for t in m.tool_calls]
        if getattr(m, "name", None):
            d["name"] = m.name
        out.append(d)
    return out


def _emit(event: dict[str, Any]) -> None:
    try:
        from langgraph.config import get_stream_writer

        get_stream_writer()(event)
    except Exception:  # outside a graph run (tests, evals): no-op
        pass


class Gateway:
    def __init__(self) -> None:
        self._models: dict[str, Any] = {}

    def chat_model(self, model: str) -> Any:
        if model not in self._models:
            from langchain.chat_models import init_chat_model

            kwargs: dict[str, Any] = {}
            # Current frontier models (Claude 5.x, GPT-5.x) reject non-default sampling settings, so temperature is
            # only sent when explicitly configured for a model that supports it.
            if (t := get_settings().temperature) is not None:
                kwargs["temperature"] = t
            if vendor_of(model) == "anthropic":
                kwargs["max_tokens"] = 4096
            self._models[model] = init_chat_model(model, **kwargs)
        return self._models[model]

    def _check_budget(self, run_id: str, planned_input: int, allowance: float = 1.0) -> None:
        """Hard per-run caps. `allowance` > 1 is a small reserve for the final answer, so a run that winds down near
        its cap can still write up what it found instead of ending with nothing."""
        s = get_settings()
        t = ledger.totals(run_id)
        if t["input_tokens"] + t["output_tokens"] + planned_input > s.run_token_budget * allowance:
            raise BudgetExceeded(f"token budget {s.run_token_budget} reached")
        if t["cost_usd"] >= s.run_cost_budget_usd * allowance:
            raise BudgetExceeded(f"cost budget ${s.run_cost_budget_usd} reached")

    async def invoke(self, *, run_id: str, agent: str, purpose: str, resolved: Resolved, messages: list[BaseMessage],
                     live_call: Callable[[], Any], simulated_call: Callable[[], tuple[Any, str, list[dict]]],
                     ) -> Any:
        """live_call() -> AIMessage | {'raw': AIMessage, 'parsed': ...};  simulated_call() -> (value, text, tool_calls)."""
        req = _serialise(messages)
        planned = sum(est_tokens(str(m["content"])) for m in req)
        self._check_budget(run_id, planned)
        t0 = time.perf_counter()
        with span(f"llm.{purpose}", kind="llm", **{"gen_ai.system": resolved.vendor, "gen_ai.request.model": resolved.model,
                                                   "gen_ai.operation.name": purpose, "switchyard.agent": agent}) as s:
            if resolved.live:
                out = await live_call()
                raw: AIMessage = out["raw"] if isinstance(out, dict) else out
                usage = raw.usage_metadata or {}
                tin, tout = usage.get("input_tokens", planned), usage.get("output_tokens", est_tokens(str(raw.content)))
                text = raw.content if isinstance(raw.content, str) else str(raw.content)
                tcalls = [{"name": t["name"], "args": t["args"]} for t in raw.tool_calls]
                value = out
            else:
                value, text, tcalls = simulated_call()
                tin, tout = planned, est_tokens(text) + 12 * len(tcalls)
            usd = cost(resolved.model if resolved.live else "simulated", tin, tout)
            s.set_attribute("gen_ai.usage.input_tokens", tin)
            s.set_attribute("gen_ai.usage.output_tokens", tout)
            s.set_attribute("switchyard.cost_usd", usd)
        call = ModelCall(uuid.uuid4().hex[:10], run_id, agent, purpose, resolved.model, resolved.vendor, resolved.live,
                         tin, tout, usd, round((time.perf_counter() - t0) * 1000, 1), req, text, tcalls)
        ledger.add(call)
        LLM_TOKENS.labels(resolved.model, "input").inc(tin)
        LLM_TOKENS.labels(resolved.model, "output").inc(tout)
        LLM_COST.labels(resolved.model).inc(usd)
        _emit({"type": "model_call", "call": call.summary(), "totals": ledger.totals(run_id)})
        return value

    async def stream(self, *, run_id: str, agent: str, resolved: Resolved, messages: list[BaseMessage],
                     simulated_text: Callable[[], str]) -> AsyncIterator[str]:
        """Token streaming for the final answer; recorded in the ledger like any other call."""
        req = _serialise(messages)
        planned = sum(est_tokens(str(m["content"])) for m in req)
        self._check_budget(run_id, planned, allowance=1.3)
        t0 = time.perf_counter()
        parts: list[str] = []
        tin, tout = planned, 0
        with span("llm.synthesize", kind="llm", **{"gen_ai.system": resolved.vendor, "gen_ai.request.model": resolved.model,
                                                   "gen_ai.operation.name": "synthesize", "switchyard.agent": agent}) as s:
            if resolved.live:
                async for chunk in self.chat_model(resolved.model).astream(messages):
                    piece = chunk.content if isinstance(chunk.content, str) else "".join(
                        b.get("text", "") for b in chunk.content if isinstance(b, dict))
                    if chunk.usage_metadata:
                        tin = chunk.usage_metadata.get("input_tokens", tin) or tin
                        tout += chunk.usage_metadata.get("output_tokens", 0)
                    if piece:
                        parts.append(piece)
                        yield piece
            else:
                import asyncio

                text = simulated_text()
                for i in range(0, len(text), 18):
                    parts.append(text[i:i + 18])
                    yield text[i:i + 18]
                    await asyncio.sleep(0.012)
            text = "".join(parts)
            tout = tout or est_tokens(text)
            usd = cost(resolved.model if resolved.live else "simulated", tin, tout)
            s.set_attribute("gen_ai.usage.input_tokens", tin)
            s.set_attribute("gen_ai.usage.output_tokens", tout)
        call = ModelCall(uuid.uuid4().hex[:10], run_id, agent, "synthesize", resolved.model, resolved.vendor, resolved.live,
                         tin, tout, usd, round((time.perf_counter() - t0) * 1000, 1), req, text)
        ledger.add(call)
        LLM_COST.labels(resolved.model).inc(usd)
        _emit({"type": "model_call", "call": call.summary(), "totals": ledger.totals(run_id)})


gateway = Gateway()
