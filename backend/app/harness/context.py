"""Context engineering: decide exactly what the model sees, inside a token budget, and record why.

Sections are ranked by priority. Pinned sections (rules, task) always fit; the rest are added best-first and
compacted or dropped when the budget runs out. The resulting *manifest* (what was included, dropped, how many
tokens) is emitted to the cockpit, so context decisions are observable, not magic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # fast estimate; good enough for budgeting (within ~10% for English)


@dataclass
class Section:
    name: str
    text: str
    priority: int  # higher = more important
    pinned: bool = False
    compactable: bool = True


@dataclass
class ContextManifest:
    budget: int
    used: int = 0
    included: list[dict[str, Any]] = field(default_factory=list)
    dropped: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"budget": self.budget, "used": self.used, "included": self.included, "dropped": self.dropped}


def compact(text: str, max_tokens: int) -> str:
    """Head + tail compaction keeps the framing and the latest detail."""
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text
    head = int(max_chars * 0.6)
    return text[:head] + "\n…[compacted]…\n" + text[-(max_chars - head - 20):]


class ContextBuilder:
    def __init__(self, budget: int) -> None:
        self.budget = budget
        self.sections: list[Section] = []

    def add(self, name: str, text: str | None, priority: int, pinned: bool = False, compactable: bool = True) -> ContextBuilder:
        if text and text.strip():
            self.sections.append(Section(name, text.strip(), priority, pinned, compactable))
        return self

    def build(self) -> tuple[str, ContextManifest]:
        m = ContextManifest(self.budget)
        chosen: list[Section] = []
        for s in sorted(self.sections, key=lambda s: (not s.pinned, -s.priority)):
            t = est_tokens(s.text)
            remaining = self.budget - m.used
            if s.pinned or t <= remaining:
                chosen.append(s)
                m.used += t
                m.included.append({"name": s.name, "tokens": t, "mode": "full"})
            elif s.compactable and remaining > 200:
                s = Section(s.name, compact(s.text, remaining - 50), s.priority)
                t2 = est_tokens(s.text)
                chosen.append(s)
                m.used += t2
                m.included.append({"name": s.name, "tokens": t2, "mode": "compacted", "original_tokens": t})
            else:
                m.dropped.append({"name": s.name, "tokens": t})
        order = {s.name: i for i, s in enumerate(self.sections)}  # keep author order for readability
        chosen.sort(key=lambda s: order[s.name])
        body = "\n\n".join(f"<{s.name}>\n{s.text}\n</{s.name}>" for s in chosen)
        return body, m


def trim_scratchpad(messages: list[BaseMessage], keep_last: int = 6) -> list[BaseMessage]:
    """Keep tool-call/result pairs intact; summarise older turns into one line each."""
    if len(messages) <= keep_last:
        return messages
    old, recent = messages[:-keep_last], messages[-keep_last:]
    # never split an AI tool call from its ToolMessage results
    while recent and isinstance(recent[0], ToolMessage):
        old.append(recent.pop(0))
    lines = []
    for msg in old:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            lines.append("called " + ", ".join(tc["name"] for tc in msg.tool_calls))
        elif isinstance(msg, ToolMessage):
            lines.append(f"result({msg.name}): {str(msg.content)[:160]}")
    head = [m for m in old if isinstance(m, (SystemMessage, HumanMessage))][:2]
    return head + [HumanMessage(content="<earlier_steps_compacted>\n" + "\n".join(lines) + "\n</earlier_steps_compacted>")] + recent
