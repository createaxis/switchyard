from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class Task(BaseModel):
    id: str = Field(description="short id like t1")
    agent: Literal["researcher", "analyst", "strategist"]
    objective: str = Field(description="one sentence, verifiable")
    success_criteria: str = Field(description="what evidence proves this task is done")


class Plan(BaseModel):
    rationale: str = Field(description="one or two sentences on the approach")
    tasks: list[Task] = Field(min_length=1, max_length=4)


class Critique(BaseModel):
    coverage: float = Field(ge=0, le=1, description="does it answer every part of the mission")
    grounding: float = Field(ge=0, le=1, description="are claims backed by cited evidence")
    actionability: float = Field(ge=0, le=1, description="could the reader act on it")
    gaps: list[str] = Field(default_factory=list, description="concrete missing pieces; empty if none")
    verdict: Literal["pass", "revise"]

    @property
    def score(self) -> float:
        return round(0.4 * self.grounding + 0.35 * self.coverage + 0.25 * self.actionability, 3)


class ToolCall(BaseModel):
    id: str
    name: str
    args: dict[str, Any]


class StepDecision(BaseModel):
    thought: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    final: str | None = None


class Usage(BaseModel):
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class StepCheck(BaseModel):
    """A second model, from another vendor, reviews one worker step."""
    verdict: Literal["ok", "concern", "reject"]
    note: str = Field(description="one sentence; what is wrong or why it's fine")


class JudgeScore(BaseModel):
    score: float = Field(ge=0, le=1)
    reasoning: str
