from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class RunState(TypedDict, total=False):
    run_id: str
    mission: str
    principal: str
    role: str
    status: str                     # running | needs_review | done | blocked | failed
    guard: dict[str, Any]
    memories: list[dict[str, Any]]
    iteration: int
    plan: dict[str, Any]
    feedback: list[str]
    findings: Annotated[list[dict[str, Any]], operator.add]
    checks: Annotated[list[dict[str, Any]], operator.add]
    proposals: Annotated[list[dict[str, Any]], operator.add]
    critiques: Annotated[list[dict[str, Any]], operator.add]
    report: str
    review: dict[str, Any]
    applied: list[dict[str, Any]]
    error: str | None


class WorkerInput(TypedDict):
    run_id: str
    mission: str
    principal: str
    role: str
    iteration: int
    memories: list[dict[str, Any]]
    task: dict[str, Any]
    prior: list[dict[str, Any]]
