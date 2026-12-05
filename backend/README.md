# Switchyard runtime (backend)

A FastAPI and LangGraph service. See the [root README](../README.md) for the architecture, the concept map and deployment.

```bash
uv sync
uv run uvicorn app.main:app --port 8001   # http://localhost:8001/docs
uv run pytest -q                          # simulated mode, no keys needed
uv run ruff check app tests
uv run python -m app.evals.runner         # golden missions through the real graph; exits non-zero below the gate
```

```
app/
  api/            REST and SSE routes (/api/v1)
  graph/          LangGraph state, nodes and builder: orchestrator, workers, critic loop, review interrupt
  harness/        agent specs, context builder
  llm/            gateway (ledger, budgets, cross-vendor resolution), reasoner, simulated reasoner, pricing
  tools/          registry (permissions → validation → policy → guarded execution) and built-in tools
  security/       guardrails, API-key RBAC and rate limiting, Allow/Ask/Forbid policy engine
  memory/         demo warehouse (SQLite), knowledge base (BM25), long-term memory
  observability/  OpenTelemetry tracing, Prometheus metrics, structlog
  runtime/        run manager (tasks, event bus, ordered event writer, resume), persistence
  evals/          dataset and runner
```

All configuration is in environment variables with the `SWITCHYARD_` prefix. They are listed in [`.env.example`](.env.example) and [`app/config.py`](app/config.py).
