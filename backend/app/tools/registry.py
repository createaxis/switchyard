"""Tool design.

A tool is a typed contract: a precise name, a description written *for the model*, a Pydantic argument schema, a
risk class, the minimum role allowed to trigger it, a timeout and a retry policy. Every call goes through one
execution path (`ToolRegistry.execute`) that enforces permissions, validates arguments, times out, retries
idempotent reads, traces, meters and sanitises output, so individual tools stay small and dumb.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app.observability.metrics import TOOL_CALLS
from app.observability.tracing import span
from app.security.auth import RANK
from app.security.guardrails import check_tool_output
from app.security.policies import policies

Risk = Literal["read", "write", "external"]


@dataclass
class ToolContext:
    run_id: str
    principal: str
    role: str
    store: Any = None
    proposals: list[dict[str, Any]] = field(default_factory=list)
    id_prefix: str = ""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable[[BaseModel, ToolContext], Awaitable[Any]]
    risk: Risk = "read"
    min_role: str = "viewer"
    requires_approval: bool = False
    timeout_s: float = 15.0
    retries: int = 1  # only applied to idempotent (read) tools
    max_output_chars: int = 4_000

    def schema(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.args.model_json_schema(),
                "risk": self.risk, "min_role": self.min_role, "requires_approval": self.requires_approval}


@dataclass
class ToolResult:
    tool: str
    ok: bool
    output: str
    latency_ms: float
    findings: list[dict[str, Any]] = field(default_factory=list)
    proposed: bool = False
    policy: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> ToolSpec:
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def subset(self, names: list[str]) -> list[ToolSpec]:
        return [self._tools[n] for n in names if n in self._tools]

    def all(self) -> list[ToolSpec]:
        return list(self._tools.values())

    async def execute(self, name: str, raw_args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        t0 = time.perf_counter()
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult(name, False, f"Unknown tool '{name}'. Available: {', '.join(self._tools)}", 0)
        with span(f"tool.{name}", kind="tool", **{"tool.name": name, "tool.risk": spec.risk,
                                                 "tool.args": json.dumps(raw_args, default=str)[:500]}) as s:
            # 1) permissions: the agent can never exceed the human it acts for
            if RANK[ctx.role] < RANK[spec.min_role]:
                TOOL_CALLS.labels(name, "denied").inc()
                s.set_attribute("tool.outcome", "denied")
                return ToolResult(name, False, f"Permission denied: '{name}' needs role {spec.min_role}, caller is {ctx.role}.",
                                  _ms(t0), [{"rule": "permission.denied", "severity": "block", "detail": spec.min_role}])
            # 2) argument validation: the error goes back to the model so it can self-correct
            try:
                args = spec.args.model_validate(raw_args)
            except ValidationError as e:
                TOOL_CALLS.labels(name, "invalid_args").inc()
                return ToolResult(name, False, f"Invalid arguments: {e.errors(include_url=False)}", _ms(t0))
            # 3) policy: Allow runs now, Ask is staged in the workspace for a person, Forbid is refused
            decision, rule = policies.evaluate(name, args.model_dump(), ctx.role)
            if spec.requires_approval and decision == "allow":
                decision = "ask"  # side-effecting tools can never be silently allowed
            s.set_attribute("policy.decision", decision)
            s.set_attribute("policy.rule", rule.id)
            policy = {"decision": decision, "rule": rule.id, "reason": rule.reason}
            if decision == "forbid":
                TOOL_CALLS.labels(name, "forbidden").inc()
                return ToolResult(name, False, f"Forbidden by policy '{rule.id}': {rule.reason}. Choose another approach.",
                                  _ms(t0), [{"rule": f"policy.{rule.id}", "severity": "block", "detail": rule.reason}], policy=policy)
            if decision == "ask":
                proposal = {"id": f"{ctx.id_prefix}act_{len(ctx.proposals) + 1}", "tool": name, "args": args.model_dump(), "risk": spec.risk,
                            "policy": policy}
                ctx.proposals.append(proposal)
                TOOL_CALLS.labels(name, "staged").inc()
                return ToolResult(name, True, f"Staged as {proposal['id']} for a person to Apply or Discard ({rule.reason}). "
                                  "It has NOT happened; describe it as proposed.", _ms(t0), proposed=True, policy=policy)
            result = await self._run(spec, args, ctx, t0, s)
            result.policy = policy
            return result

    async def run_approved(self, name: str, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        spec = self._tools[name]
        t0 = time.perf_counter()
        with span(f"tool.{name}.approved", kind="tool", **{"tool.name": name, "tool.risk": spec.risk}) as s:
            return await self._run(spec, spec.args.model_validate(args), ctx, t0, s)

    async def _run(self, spec: ToolSpec, args: BaseModel, ctx: ToolContext, t0: float, s: Any) -> ToolResult:
        attempts = 1 + (spec.retries if spec.risk == "read" else 0)
        last_err = ""
        for attempt in range(attempts):
            try:
                out = await asyncio.wait_for(spec.fn(args, ctx), timeout=spec.timeout_s)
                text = out if isinstance(out, str) else json.dumps(out, default=str, ensure_ascii=False)
                if len(text) > spec.max_output_chars:
                    text = text[: spec.max_output_chars] + f"\n…[truncated {len(text) - spec.max_output_chars} chars]"
                guard = check_tool_output(text)
                TOOL_CALLS.labels(spec.name, "ok").inc()
                s.set_attribute("tool.outcome", "ok")
                s.set_attribute("tool.attempts", attempt + 1)
                return ToolResult(spec.name, True, guard.text, _ms(t0), [f.__dict__ for f in guard.findings])
            except TimeoutError:
                last_err = f"timed out after {spec.timeout_s}s"
            except Exception as exc:  # tool errors are data for the model, not crashes
                last_err = f"{type(exc).__name__}: {exc}"
            await asyncio.sleep(0.2 * (2 ** attempt))
        TOOL_CALLS.labels(spec.name, "error").inc()
        s.set_attribute("tool.outcome", "error")
        return ToolResult(spec.name, False, f"Tool failed: {last_err}", _ms(t0))


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


registry = ToolRegistry()
