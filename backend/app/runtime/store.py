"""Run and event persistence (SQLAlchemy 2 async). SQLite locally; Postgres in production via DATABASE_URL."""
from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import JSON, Float, Integer, String, Text, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    mission: Mapped[str] = mapped_column(Text)
    principal: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24), index=True)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)
    report: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class EventRow(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(32))
    data: Mapped[str] = mapped_column(Text)


class Repo:
    def __init__(self, url: str) -> None:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)

    async def init(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def create_run(self, run_id: str, mission: str, principal: str, role: str) -> None:
        async with self.session() as s, s.begin():
            s.add(RunRow(id=run_id, mission=mission, principal=principal, role=role, status="queued", summary={}))

    async def update_run(self, run_id: str, **fields: Any) -> None:
        async with self.session() as s, s.begin():
            row = await s.get(RunRow, run_id)
            if row:
                for k, v in fields.items():
                    setattr(row, k, v)
                row.updated_at = time.time()

    async def get_run(self, run_id: str) -> dict[str, Any] | None:
        async with self.session() as s:
            row = await s.get(RunRow, run_id)
            return _run_dict(row) if row else None

    async def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        async with self.session() as s:
            rows = (await s.execute(select(RunRow).order_by(RunRow.created_at.desc()).limit(limit))).scalars()
            return [_run_dict(r, brief=True) for r in rows]

    async def spend_since(self, since: float) -> float:
        """Settled spend of runs created after `since` (portable: summed in Python, not JSON SQL)."""
        async with self.session() as s:
            rows = (await s.execute(select(RunRow.summary).where(RunRow.created_at >= since))).scalars()
            return round(sum(float((r or {}).get("cost_usd") or 0) for r in rows), 6)

    async def add_event(self, run_id: str, seq: int, event: dict[str, Any]) -> None:
        async with self.session() as s, s.begin():
            s.add(EventRow(run_id=run_id, seq=seq, type=str(event.get("type")), data=json.dumps(event, default=str)))

    async def add_events(self, batch: list[tuple[str, int, dict[str, Any]]]) -> None:
        """One transaction per batch: a single ordered writer keeps SQLite free of lock contention."""
        async with self.session() as s, s.begin():
            s.add_all([EventRow(run_id=r, seq=q, type=str(e.get("type")), data=json.dumps(e, default=str)) for r, q, e in batch])

    async def max_seq(self, run_id: str) -> int:
        async with self.session() as s:
            return (await s.execute(select(func.max(EventRow.seq)).where(EventRow.run_id == run_id))).scalar() or 0

    async def events(self, run_id: str, after: int = -1) -> list[dict[str, Any]]:
        async with self.session() as s:
            rows = (await s.execute(select(EventRow).where(EventRow.run_id == run_id, EventRow.seq > after)
                                    .order_by(EventRow.seq))).scalars()
            return [json.loads(r.data) for r in rows]

    async def stats(self) -> dict[str, Any]:
        async with self.session() as s:
            rows = (await s.execute(select(RunRow.status, func.count()).group_by(RunRow.status))).all()
            return {status: n for status, n in rows}


def _run_dict(r: RunRow, brief: bool = False) -> dict[str, Any]:
    d = {"id": r.id, "mission": r.mission, "principal": r.principal, "role": r.role, "status": r.status,
         "created_at": r.created_at, "updated_at": r.updated_at, "summary": r.summary or {}}
    if not brief:
        d["report"] = r.report
    return d
