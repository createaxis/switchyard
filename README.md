# Switchyard

**A multi-agent runtime where one vendor's model does the work, another vendor's model checks every step, every model call lands on a priced ledger, and nothing touches the outside world until a person applies it.**

Built with LangGraph, FastAPI and Next.js by CreateAxis Solutions.

```
mission ─▶ Guard ─▶ Recall ─▶ Planner ─┬─▶ Researcher ─┐
                                ▲      ├─▶ Analyst ────┼─▶ Critic ─▶ Synthesize ─▶ Review ─▶ Remember
                                │      └─▶ Strategist ─┘     │                    (Apply / Discard)
                                └──────── re-plan if gaps ◀──┘
                     every worker step ──▶ cross-vendor checker (ok / concern / reject)
```

| | |
|---|---|
| **Backend** | Python 3.13, LangGraph 1.2, LangChain 1.5, FastAPI, SQLAlchemy async (SQLite or Postgres), OpenTelemetry, Prometheus, structlog. Deploys to Railway from `backend/Dockerfile`. |
| **Frontend** | Next.js 16 (App Router, Cache Components), React 19, Tailwind CSS 4, shadcn/ui on Base UI, React Flow, Motion. Deploys to Vercel from `frontend/`. |
| **Runs without keys** | With no API key set, a deterministic simulated reasoner drives the *real* graph, tools, policies and guardrails. CI and keyless demos use it, and it costs nothing. Add keys and it goes live. |

---

## What it demonstrates

| Capability | What happens |
|---|---|
| **Cross-vendor step checks** | Every tool call a worker makes is reviewed by a model from a *different* vendor (default: Claude works, GPT checks). The verdict goes back into the worker's context. If the second vendor's key is missing, the runtime falls back to same-vendor checking and says so in the UI and the API. |
| **Model gateway ledger** | Every LLM call records purpose, agent, vendor, model, the full message list, tokens, latency and cost. Per-run token and dollar budgets are enforced *before* each call. |
| **Allow / Ask / Forbid policies** | First-match-wins rules on tool name, argument regex and role. *Forbid* blocks the call. *Ask* stages it. *Allow* runs it. Admins can edit them live through `PUT /api/v1/policies`. |
| **Workspace review** | Side effects such as tickets and channel messages are staged as a diff. A person applies or discards each one. If nobody answers within `ASK_TIMEOUT_S`, an *Ask* is auto-discarded. Runs pause with LangGraph `interrupt()` and resume from a durable checkpoint, even after a restart. |
| **Bounded loop** | Plan → act → critique → re-plan, capped by iterations, steps per worker, tokens and dollars. The critic's score is weighted 40% grounding, 35% coverage and 25% actionability. |
| **Guardrails** | Direct prompt injection is blocked before any model call. Tool output is wrapped as untrusted data, so an injected instruction in a document is quarantined, not obeyed. Secrets, card numbers (Luhn-checked), emails and phone numbers are redacted. Output is checked for leaks. |
| **Observability** | OpenTelemetry spans with GenAI semantic attributes for every node, LLM call and tool call, exportable to any OTLP backend. Prometheus metrics at `/metrics`. JSON logs carry trace and run ids. A live trace waterfall in the UI. |
| **Replayable runs** | Every event is persisted in order by a single writer. Opening any run replays its timeline, checks, ledger and trace. The SSE stream resumes with `Last-Event-ID`. |

## The ten agent-engineering concepts, mapped to code

| Concept | Where | How |
|---|---|---|
| Harness engineering | [`backend/app/harness/specs.py`](backend/app/harness/specs.py) | Declarative, versioned `AgentSpec`s: rules, tools, model, budgets, output contract. |
| Loop engineering | [`backend/app/graph/builder.py`](backend/app/graph/builder.py) | Critic-driven re-planning, bounded by iterations, steps, tokens and dollars. |
| Context engineering | [`backend/app/harness/context.py`](backend/app/harness/context.py) | Token-budgeted, ranked context with pinning, compaction and an inspectable manifest (the cockpit's *Context* tab). |
| Tool design | [`backend/app/tools/`](backend/app/tools/) | Typed contracts, risk classes, minimum roles, timeouts, retries for reads only, output truncation and one guarded execution path. |
| Memory architecture | [`backend/app/memory/`](backend/app/memory/) | Short-term memory in the checkpointer, long-term lessons in the LangGraph store, a BM25 knowledge base with contextual chunk headers, and a read-only SQL warehouse. |
| Orchestration | [`backend/app/graph/nodes.py`](backend/app/graph/nodes.py) | Orchestrator plus workers, with parallel fan-out through `Send` and a critic gate. |
| Guardrails & permissions | [`backend/app/security/`](backend/app/security/) | Input, tool-output and output guards, API-key RBAC (viewer < operator < admin), the policy engine and a rate limiter. |
| Evals | [`backend/app/evals/`](backend/app/evals/) | Golden missions run through the real graph. Deterministic graders count for 70% and an LLM judge for 30%. A pass rate of at least 80% gates CI. |
| Human-in-the-loop | [`backend/app/graph/nodes.py`](backend/app/graph/nodes.py) (`review`) | `interrupt()` → Review → Apply/Discard, with an Ask timeout. |
| Observability | [`backend/app/observability/`](backend/app/observability/) | OTel tracing, a model-call ledger, Prometheus metrics and structured logs. |

## Run it locally

Prerequisites: [uv](https://docs.astral.sh/uv/), Node 22+ and pnpm.

```bash
# backend: http://localhost:8001 (docs at /docs)
cd backend
uv sync
uv run uvicorn app.main:app --port 8001

# frontend: http://localhost:3000
cd frontend
pnpm install
pnpm dev
```

The frontend calls `http://localhost:8001` by default. To point it elsewhere, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`; see [`frontend/.env.example`](frontend/.env.example).

To run live models, copy [`backend/.env.example`](backend/.env.example) to `backend/.env` and set `ANTHROPIC_API_KEY` and `OPENAI_API_KEY`.

```bash
cd backend
uv run pytest -q                    # unit and API tests (simulated mode, no keys needed)
uv run ruff check app tests
uv run python -m app.evals.runner   # eval suite; writes app/evals/latest_results.json
```

## Deploy

### Backend on Railway

1. Create a service from this repo with the **root directory** set to `backend`. Railway builds `backend/Dockerfile` (see [`backend/railway.json`](backend/railway.json)) and health-checks `/healthz`.
2. Attach a volume at `/data`. The image stores SQLite at `/data/switchyard.db`. Railway mounts volumes as root, so also set `RAILWAY_RUN_UID=0`; otherwise the non-root app user cannot write there. For Postgres, add a Railway Postgres service and set `SWITCHYARD_DATABASE_URL` to its URL.
3. Set the service variables:

   | Variable | Value |
   |---|---|
   | `SWITCHYARD_ENV` | `prod` (already the image default) |
   | `SWITCHYARD_API_KEYS` | `demo-viewer:viewer,demo-operator:operator,<random 32+ chars>:admin` |
   | `SWITCHYARD_CORS_ORIGINS` | your Vercel URL, e.g. `https://switchyard.vercel.app` (`*.vercel.app` previews are allowed automatically) |
   | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | optional; without them the service runs simulated |
   | `SWITCHYARD_DAILY_COST_BUDGET_USD` | service-wide 24h spend cap; the default is `5.0` |
   | `SWITCHYARD_OTLP_ENDPOINT`, `SWITCHYARD_OTLP_HEADERS` | optional trace export |

   In `prod`, an admin key that is a known placeholder or shorter than 24 characters is ignored.

### Frontend on Vercel

1. Import the repo with the **root directory** set to `frontend`. The framework is detected as Next.js.
2. Set `NEXT_PUBLIC_API_URL` to the Railway URL. Set `NEXT_PUBLIC_DEMO_KEY` to the operator key the public demo should use.

> The demo operator key ships to the browser by design, so visitors can start runs. Exposure is limited by RBAC (operators cannot change policies), a per-key rate limit, per-run token and dollar budgets, a concurrent-run limit and the service-wide 24h spend cap.

## API

OpenAPI docs are served at `/docs`. The main routes, all under `/api/v1`:

| Route | |
|---|---|
| `GET /meta` | mode, models, budgets, agents, tools, topology, concepts |
| `POST /runs` · `GET /runs` · `GET /runs/{id}` | start (operator), list, detail |
| `GET /runs/{id}/events` | SSE stream: replay and then live, resumable with `Last-Event-ID` |
| `POST /runs/{id}/review` · `POST /runs/{id}/cancel` | apply or discard staged actions; cancel a run |
| `GET /runs/{id}/calls[/{call_id}]` | model-call ledger and full conversations |
| `GET /runs/{id}/trace` · `GET /runs/{id}/workspace` | spans; the staged diff |
| `GET/PUT /policies` | read; replace (admin only) |
| `GET /memory` · `DELETE /memory/{id}` | long-term lessons |
| `GET /evals` · `POST /evals/run` · `GET /stats` | eval results, run the suite, aggregates |

## Repository layout

```
backend/    FastAPI + LangGraph runtime, tests, evals, Dockerfile, railway.json
frontend/   Next.js cockpit: landing, live run cockpit, run history, evals
.github/    CI: lint, tests, eval gate, frontend lint + build
```

## Scaling notes

- **State:** graph state lives in the checkpointer, not in process memory. Swap `AsyncSqliteSaver` for `AsyncPostgresSaver` to run several replicas.
- **Event fan-out:** the event bus is in-process. Behind a load balancer, replace `Bus` in `runtime/manager.py` with Redis Streams or NATS. The persisted, sequence-numbered event log already supports resumable consumers.
- **Long-term memory:** it uses `InMemoryStore` for the demo. `PostgresStore` is a drop-in replacement.
