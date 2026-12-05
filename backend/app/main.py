from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.routes import router
from app.config import get_settings
from app.graph.builder import build_graph
from app.memory.dataset import build as build_dataset
from app.observability.logging import log, setup_logging
from app.observability.tracing import setup_tracing
from app.runtime.manager import RunManager
from app.runtime.store import Repo
from app.tools.builtin import register_builtin_tools


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level, json=s.env != "dev")
    setup_tracing(s.service_name, s.otlp_endpoint, s.otlp_headers)
    build_dataset()
    register_builtin_tools()
    repo = Repo(s.database_url)
    await repo.init()

    # Durable short-term memory: graph checkpoints survive restarts, so a run paused for review can be resumed later.
    saver_cm = None
    if s.database_url.startswith("sqlite"):
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        path = s.database_url.split("///", 1)[-1].replace(".db", "-checkpoints.db")
        saver_cm = AsyncSqliteSaver.from_conn_string(path)
        checkpointer = await saver_cm.__aenter__()
    else:
        checkpointer = InMemorySaver()  # for Postgres deployments swap in AsyncPostgresSaver
    store = InMemoryStore()
    graph = build_graph(checkpointer, store)
    app.state.graph, app.state.store, app.state.repo = graph, store, repo
    app.state.manager = RunManager(graph, repo)
    log.info("startup", env=s.env, llm_mode=s.llm_mode)
    yield
    await app.state.manager.flush()
    if saver_cm:
        await saver_cm.__aexit__(None, None, None)
    await repo.engine.dispose()


app = FastAPI(title="Switchyard runtime", version="1.0.0", lifespan=lifespan,
              description="Multi-agent runtime with cross-vendor checks, a model-call ledger, Allow/Ask/Forbid policies "
                          "and human review. Built by CreateAxis.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_origin_regex=r"https://.*\.vercel\.app",
                   allow_methods=["*"], allow_headers=["*"])


class RequestContext:
    """Pure ASGI middleware: request ids + access logs without buffering streaming (SSE) responses,
    which Starlette's BaseHTTPMiddleware (@app.middleware("http")) is prone to do."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        rid = headers.get(b"x-request-id", b"").decode() or uuid.uuid4().hex[:12]
        path, t0, status = scope["path"], time.perf_counter(), 500
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started, status = True, message["status"]
                message.setdefault("headers", [])
                message["headers"] = [*message["headers"], (b"x-request-id", rid.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            log.exception("unhandled", path=path, request_id=rid)
            if not started:
                await JSONResponse({"detail": "internal error", "request_id": rid}, status_code=500)(scope, receive, send)
        finally:
            if not path.startswith(("/metrics", "/healthz")) and "/events" not in path:
                log.info("http", method=scope["method"], path=path, status=status,
                         ms=round((time.perf_counter() - t0) * 1000, 1), request_id=rid)


app.add_middleware(RequestContext)
app.include_router(router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(request: Request) -> dict[str, str]:
    await request.app.state.repo.stats()
    return {"status": "ready"}


@app.get("/metrics")
async def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "switchyard", "docs": "/docs", "openapi": "/openapi.json"}


_ = Path  # keep import for type checkers
