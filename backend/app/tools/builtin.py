"""Built-in tools. Descriptions are written for the model: when to use the tool, what it returns, and its limits."""
from __future__ import annotations

import ast
import asyncio
import operator
import re
import sqlite3
import time
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings
from app.memory import longterm
from app.memory.dataset import connect_readonly, schema_description
from app.memory.knowledge import knowledge_base
from app.tools.registry import ToolContext, ToolSpec, registry

# ---------------------------------------------------------------- knowledge base


class KbArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=300, description="Keywords or a question, e.g. 'EU latency v4.2 root cause'")
    k: int = Field(4, ge=1, le=8)


async def kb_search(a: KbArgs, ctx: ToolContext) -> list[dict[str, Any]]:
    return [{"source": h.chunk.source, "section": h.chunk.heading, "score": h.score, "matched": list(h.matched),
             "trusted": h.chunk.trusted, "text": h.chunk.text[:900]} for h in knowledge_base().search(a.query, a.k)]


# ---------------------------------------------------------------- SQL (read-only)


class SqlArgs(BaseModel):
    sql: str = Field(..., description="A single read-only SELECT (or WITH ... SELECT) statement in SQLite dialect.")

    @field_validator("sql")
    @classmethod
    def read_only(cls, v: str) -> str:
        s = v.strip().rstrip(";")
        if ";" in s:
            raise ValueError("only one statement allowed")
        if not re.match(r"^(select|with)\b", s, re.I):
            raise ValueError("only SELECT / WITH queries are allowed")
        if re.search(r"\b(insert|update|delete|drop|alter|attach|pragma|create|replace|vacuum)\b", s, re.I):
            raise ValueError("write or admin keywords are not allowed")
        return s


_con: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _con
    if _con is None:
        _con = connect_readonly()
    return _con


def _run_sql(sql: str, max_rows: int = 200, budget_s: float = 3.0) -> dict[str, Any]:
    con = _db()
    deadline = time.monotonic() + budget_s
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)  # abort runaway queries
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(max_rows + 1)
    finally:
        con.set_progress_handler(None, 0)
    return {"columns": cols, "rows": [list(r) for r in rows[:max_rows]], "truncated": len(rows) > max_rows}


async def sql_query(a: SqlArgs, ctx: ToolContext) -> dict[str, Any]:
    return await asyncio.to_thread(_run_sql, a.sql)


# ---------------------------------------------------------------- calculator (safe AST, no eval)

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        if isinstance(node.op, ast.Pow) and abs(_eval(node.right)) > 12:
            raise ValueError("exponent too large")
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("only numbers and + - * / % ** are allowed")


class CalcArgs(BaseModel):
    expression: str = Field(..., max_length=200, description="Arithmetic only, e.g. '(440-210)/210*100'")


async def calculator(a: CalcArgs, ctx: ToolContext) -> str:
    return str(round(_eval(ast.parse(a.expression, mode="eval")), 6))


# ---------------------------------------------------------------- HTTP fetch (allowlisted)


class FetchArgs(BaseModel):
    url: str = Field(..., description="https URL on an allowlisted documentation host")


async def http_fetch(a: FetchArgs, ctx: ToolContext) -> str:
    u = urlparse(a.url)
    if u.scheme != "https" or (u.hostname or "").lower() not in get_settings().allowlist:
        raise PermissionError(f"host not allowlisted: {u.hostname}")
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, headers={"User-Agent": "switchyard-agent/1.0"}) as c:
        r = await c.get(a.url)
        r.raise_for_status()
        text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", r.text[:400_000], flags=re.S | re.I)
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()[:6_000]


# ---------------------------------------------------------------- memory


class RecallArgs(BaseModel):
    query: str = Field(..., max_length=300)


async def recall_memory(a: RecallArgs, ctx: ToolContext) -> list[dict[str, Any]]:
    return await longterm.recall(ctx.store, ctx.principal, a.query) if ctx.store else []


# ---------------------------------------------------------------- side-effecting tools (human approval required)

TICKETS: list[dict[str, Any]] = []
OUTBOX: list[dict[str, Any]] = []


class TicketArgs(BaseModel):
    title: str = Field(..., max_length=120)
    body: str = Field(..., max_length=2_000)
    priority: Literal["P1", "P2", "P3"] = "P2"
    owner_team: Literal["platform", "sre", "customer-success", "product"] = "platform"


async def create_ticket(a: TicketArgs, ctx: ToolContext) -> dict[str, Any]:
    t = {"id": f"NW-{1000 + len(TICKETS)}", **a.model_dump(), "run_id": ctx.run_id}
    TICKETS.append(t)
    return t


class NotifyArgs(BaseModel):
    channel: Literal["#exec-updates", "#customer-success", "#incidents"]
    message: str = Field(..., max_length=1_500)


async def notify_channel(a: NotifyArgs, ctx: ToolContext) -> dict[str, Any]:
    m = {"id": f"msg_{len(OUTBOX) + 1}", **a.model_dump(), "run_id": ctx.run_id}
    OUTBOX.append(m)  # a real deployment posts to Slack/Teams here
    return m


def register_builtin_tools() -> None:
    if registry.get("kb_search"):
        return
    registry.register(ToolSpec("kb_search", "Search the internal knowledge base (release notes, postmortems, pricing, SLA, playbooks). "
                               "Returns ranked passages with source and a 'trusted' flag. Cite sources you use.", KbArgs, kb_search))
    registry.register(ToolSpec("sql_query", "Run ONE read-only SQLite query on the analytics warehouse. Schema:\n" + schema_description() +
                               "\nReturns up to 200 rows. Aggregate in SQL rather than fetching raw rows.", SqlArgs, sql_query, timeout_s=8))
    registry.register(ToolSpec("calculator", "Exact arithmetic for percentages, deltas and ratios. Never do math in your head.", CalcArgs, calculator))
    registry.register(ToolSpec("http_fetch", "Fetch text from an allowlisted public documentation page. Use only when the knowledge base lacks it.",
                               FetchArgs, http_fetch, risk="external", min_role="operator", timeout_s=12))
    registry.register(ToolSpec("recall_memory", "Look up lessons and preferences saved from this user's previous runs.", RecallArgs, recall_memory))
    registry.register(ToolSpec("create_ticket", "Propose a tracked work item for a team. Requires human approval before it is created.",
                               TicketArgs, create_ticket, risk="write", min_role="operator", requires_approval=True))
    registry.register(ToolSpec("notify_channel", "Propose posting a message to a company channel. Requires human approval before it is sent.",
                               NotifyArgs, notify_channel, risk="external", min_role="operator", requires_approval=True))
