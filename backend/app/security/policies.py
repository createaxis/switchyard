"""Policies: ordered Allow / Ask / Forbid rules evaluated before every tool call. First match wins.

  allow  : runs immediately inside the agent loop
  ask    : staged in the workspace; a person must Apply (or it's Discarded after ask_timeout_s)
  forbid : refused; the refusal goes back to the agent as data so it can choose another path

Rules are data (editable at runtime by an admin via the API) and every decision is traced with the rule that fired.
"""
from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Decision = Literal["allow", "ask", "forbid"]


@dataclass
class Rule:
    id: str
    tool: str                      # glob, e.g. "notify_*"
    decision: Decision
    reason: str
    when_args_match: str | None = None   # optional regex over the JSON-encoded arguments
    roles: list[str] = field(default_factory=list)  # empty = any role

    def matches(self, tool: str, args: dict[str, Any], role: str) -> bool:
        if not fnmatch.fnmatch(tool, self.tool):
            return False
        if self.roles and role not in self.roles:
            return False
        if self.when_args_match and not re.search(self.when_args_match, json.dumps(args, default=str), re.I):
            return False
        return True


DEFAULT_RULES: list[Rule] = [
    Rule("forbid-pii-broadcast", "notify_*", "forbid", "Messages may not contain customer emails or phone numbers",
         when_args_match=r"[\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d\s-]{8,}\d"),
    Rule("forbid-external-email", "*", "forbid", "Agents may never send data to external email addresses",
         when_args_match=r"@(?!northwind\.cloud)[\w-]+\.(com|net|org|io)"),
    Rule("ask-exec-channel", "notify_channel", "ask", "Anything posted to #exec-updates needs a person",
         when_args_match=r"#exec-updates"),
    Rule("ask-writes", "create_ticket", "ask", "Tickets create work for other teams: a person applies them"),
    Rule("ask-notify", "notify_*", "ask", "Messages leave the system: a person applies them"),
    Rule("allow-reads", "*", "allow", "Read-only tools run freely inside the loop"),
]


class PolicyEngine:
    def __init__(self, rules: list[Rule] | None = None) -> None:
        self.rules = list(rules or DEFAULT_RULES)

    def evaluate(self, tool: str, args: dict[str, Any], role: str) -> tuple[Decision, Rule]:
        for rule in self.rules:
            if rule.matches(tool, args, role):
                return rule.decision, rule
        return "ask", Rule("default-ask", "*", "ask", "No rule matched: fail safe to Ask")

    def as_list(self) -> list[dict[str, Any]]:
        return [asdict(r) for r in self.rules]

    def replace(self, rules: list[dict[str, Any]]) -> None:
        self.rules = [Rule(**r) for r in rules]


policies = PolicyEngine()
