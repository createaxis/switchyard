"""Run manager: executes graphs as background tasks, fans events out to subscribers, persists them, and resumes
runs paused for human review. The event bus is in-process (one node); swap `Bus` for Redis Streams/NATS to run many
workers behind a load balancer: the graph state already lives in the checkpointer, not in memory."""
from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any

from langgraph.types import Command

from app.config import get_settings
from app.llm.gateway import ledger
from app.observability.logging import log
from app.observability.metrics import ACTIVE_RUNS, RUNS
from app.observability.tracing import current_run_id, recorder, span
from app.runtime.store import Repo

TERMINAL = {"done", "blocked", "failed", "cancelled"}


class Bus:
    def __init__(self) -> None:
        self.subs: dict[str, set[asyncio.Queue[dict[str, Any] | None]]] = defaultdict(set)

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        for q in list(self.subs.get(run_id, ())):
            q.put_nowait(event)

    def subscribe(self, run_id: str) -> asyncio.Queue[dict[str, Any] | None]:
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=10_000)
        self.subs[run_id].add(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue) -> None:
        self.subs[run_id].discard(q)


class RunManager:
    def __init__(self, graph: Any, repo: Repo) -> None:
        self.graph = graph
        self.repo = repo
        self.bus = Bus()
        self.seq: dict[str, int] = defaultdict(int)
        self.tasks: dict[str, asyncio.Task] = {}
        self.timeouts: dict[str, asyncio.Task] = {}
        # Events are persisted by ONE writer task, in publish order and in batches. Fire-and-forget writes per event
        # would race each other on SQLite and could drop or reorder history.
        self._writes: asyncio.Queue[tuple[str, int, dict[str, Any]]] = asyncio.Queue()
        self._writer: asyncio.Task | None = None
        recorder.listeners.append(self._on_span)

    # ---------------------------------------------------------------- events
    def _on_span(self, run_id: str, s: dict[str, Any]) -> None:
        if s["kind"] in ("node", "tool", "llm"):
            self._publish(run_id, {"type": "span", "span": s})  # persisted: Trace survives replays and restarts

    def _publish(self, run_id: str, event: dict[str, Any], persist: bool = True) -> None:
        event.setdefault("ts", time.time())
        if persist:
            self.seq[run_id] += 1
            event["seq"] = self.seq[run_id]
            self._writes.put_nowait((run_id, event["seq"], event))
            if self._writer is None or self._writer.done():
                self._writer = asyncio.get_running_loop().create_task(self._write_loop())
        self.bus.publish(run_id, event)

    async def _write_loop(self) -> None:
        while True:
            batch = [await self._writes.get()]
            while not self._writes.empty() and len(batch) < 500:
                batch.append(self._writes.get_nowait())
            for attempt in range(3):
                try:
                    await self.repo.add_events(batch)
                    break
                except Exception as exc:  # keep the writer alive; a lost batch is logged, never silent
                    if attempt == 2:
                        log.error("event_write_failed", events=len(batch), error=str(exc))
                    await asyncio.sleep(0.2 * (attempt + 1))
            for _ in batch:
                self._writes.task_done()

    async def flush(self) -> None:
        """Wait until every published event is durable (used before replays and on shutdown)."""
        if self._writer and not self._writer.done():
            await self._writes.join()

    async def subscribe(self, run_id: str, after: int = -1) -> AsyncIterator[dict[str, Any]]:
        q = self.bus.subscribe(run_id)
        await self.flush()  # replay must see everything published so far; live events after this come via the queue
        try:
            last = after
            for e in await self.repo.events(run_id, after):  # replay history, then go live
                last = e.get("seq", last)
                yield e
            run = await self.repo.get_run(run_id)
            if run and run["status"] in TERMINAL and run_id not in self.tasks:
                yield {"type": "run_end", "status": run["status"]}
                return
            while True:
                e = await q.get()
                if e is None:
                    return
                if e.get("seq") is not None and e["seq"] <= last:
                    continue
                yield e
                if e["type"] == "run_end":
                    return
        finally:
            self.bus.unsubscribe(run_id, q)

    # ---------------------------------------------------------------- lifecycle
    async def admit(self) -> str | None:
        """Service-level admission control; returns a reason to refuse, or None."""
        s = get_settings()
        active = sum(1 for t in self.tasks.values() if not t.done())
        if active >= s.max_active_runs:
            return f"{active} runs already in flight (limit {s.max_active_runs}); try again shortly"
        spent = await self.repo.spend_since(time.time() - 86_400)
        if spent >= s.daily_cost_budget_usd:
            return f"24h spend budget reached (${spent:.2f} of ${s.daily_cost_budget_usd:.2f})"
        return None

    async def start(self, mission: str, principal: str, role: str) -> str:
        run_id = "run_" + uuid.uuid4().hex[:12]
        await self.repo.create_run(run_id, mission, principal, role)
        inp = {"run_id": run_id, "mission": mission, "principal": principal, "role": role}
        self.tasks[run_id] = asyncio.create_task(self._execute(run_id, inp))
        return run_id

    async def resume(self, run_id: str, decisions: dict[str, str], by: str, note: str | None = None) -> None:
        run = await self.repo.get_run(run_id)
        if not run or run["status"] != "needs_review":
            raise ValueError("run is not waiting for review")
        if run_id not in self.seq:  # resumed after a restart: continue the persisted sequence instead of colliding with it
            self.seq[run_id] = await self.repo.max_seq(run_id)
        if t := self.timeouts.pop(run_id, None):
            t.cancel()
        self._publish(run_id, {"type": "review_decision", "decisions": decisions, "by": by, "note": note})
        self.tasks[run_id] = asyncio.create_task(self._execute(run_id, Command(resume={"decisions": decisions, "by": by, "note": note})))

    async def cancel(self, run_id: str) -> bool:
        t = self.tasks.get(run_id)
        if t and not t.done():
            t.cancel()
            return True
        return False

    async def _ask_timeout(self, run_id: str, seconds: int) -> None:
        await asyncio.sleep(seconds)
        self.timeouts.pop(run_id, None)  # don't let resume() cancel this very task
        log.warning("ask_timeout", run_id=run_id)
        await self.resume(run_id, {}, by="policy:ask-timeout", note=f"No decision within {seconds}s: all staged actions discarded")

    async def _execute(self, run_id: str, inp: Any) -> None:
        cfg = {"configurable": {"thread_id": run_id}, "recursion_limit": 60}
        token = current_run_id.set(run_id)
        ACTIVE_RUNS.inc()
        status = "running"
        await self.repo.update_run(run_id, status="running")
        self._publish(run_id, {"type": "run_start" if isinstance(inp, dict) else "run_resume"})
        try:
            with span("run", kind="run", **{"switchyard.resumed": not isinstance(inp, dict)}):
                async for mode, chunk in self.graph.astream(inp, cfg, stream_mode=["updates", "custom"]):
                    if mode == "custom":
                        self._publish(run_id, chunk, persist=chunk.get("type") != "token")
                    elif "__interrupt__" in chunk:
                        payload = chunk["__interrupt__"][0].value
                        status = "needs_review"
                        self._publish(run_id, {**payload, "type": "review_required"})
            snap = await self.graph.aget_state(cfg)
            values = snap.values
            if status != "needs_review":
                status = values.get("status", "done") or "done"
                if status == "running":
                    status = "done"
            summary = {**ledger.totals(run_id), "iterations": values.get("iteration", 1),
                       "score": (values.get("critiques") or [{}])[-1].get("score"),
                       "checks": len(values.get("checks", [])),
                       "concerns": sum(1 for c in values.get("checks", []) if c["verdict"] != "ok"),
                       "staged": len(values.get("proposals", [])), "applied": values.get("applied", [])}
            await self.repo.update_run(run_id, status=status, report=values.get("report"), summary=summary)
            if status == "needs_review":
                self.timeouts[run_id] = asyncio.create_task(self._ask_timeout(run_id, get_settings().ask_timeout_s))
                self._publish(run_id, {"type": "paused", "summary": summary})
            else:
                RUNS.labels(status).inc()
                self._publish(run_id, {"type": "run_end", "status": status, "summary": summary, "report": values.get("report")})
        except asyncio.CancelledError:
            await self.repo.update_run(run_id, status="cancelled")
            RUNS.labels("cancelled").inc()
            self._publish(run_id, {"type": "run_end", "status": "cancelled"})
        except Exception as exc:  # noqa: BLE001
            log.exception("run_failed", run_id=run_id)
            await self.repo.update_run(run_id, status="failed", report=f"Run failed: {type(exc).__name__}: {exc}")
            RUNS.labels("failed").inc()
            self._publish(run_id, {"type": "run_end", "status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        finally:
            ACTIVE_RUNS.dec()
            current_run_id.reset(token)
            self.tasks.pop(run_id, None)
