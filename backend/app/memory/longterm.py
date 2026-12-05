"""Memory architecture.

  short-term  : the LangGraph checkpointer (per-thread state; survives interrupts and resumes)
  long-term   : a LangGraph BaseStore namespace per principal: lessons and preferences learned from past runs
  knowledge   : the BM25 knowledge base (app.memory.knowledge)

Agents read long-term memory before planning and write distilled lessons after a run. Writing is selective (only
critic feedback and final insights) so memory stays small, relevant and auditable.
"""
from __future__ import annotations

import time
import uuid
from typing import Any

from langgraph.store.base import BaseStore

from app.memory.knowledge import tokenize


def ns(principal: str) -> tuple[str, ...]:
    return ("memories", principal)


async def recall(store: BaseStore, principal: str, query: str, k: int = 3) -> list[dict[str, Any]]:
    items = await store.asearch(ns(principal), limit=200)
    q = set(tokenize(query))
    scored = []
    for it in items:
        text = it.value.get("text", "")
        overlap = len(q & set(tokenize(text)))
        if overlap:
            recency = 1 / (1 + (time.time() - it.value.get("ts", 0)) / 86_400)
            scored.append((overlap + 0.5 * recency, it))
    scored.sort(key=lambda x: -x[0])
    return [{"id": it.key, **it.value, "score": round(s, 3)} for s, it in scored[:k]]


async def remember(store: BaseStore, principal: str, text: str, kind: str, run_id: str) -> str:
    key = uuid.uuid4().hex[:12]
    await store.aput(ns(principal), key, {"text": text[:600], "kind": kind, "run_id": run_id, "ts": time.time()})
    return key


async def list_memories(store: BaseStore, principal: str) -> list[dict[str, Any]]:
    items = await store.asearch(ns(principal), limit=100)
    return sorted(({"id": i.key, **i.value} for i in items), key=lambda m: -m.get("ts", 0))


async def forget(store: BaseStore, principal: str, key: str) -> None:
    await store.adelete(ns(principal), key)
