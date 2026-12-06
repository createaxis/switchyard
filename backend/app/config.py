"""Runtime configuration. Every knob is an environment variable (12-factor)."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_ADMIN_KEYS = {"dev-admin", "change-me-admin", "admin"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SWITCHYARD_", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    service_name: str = "switchyard-runtime"

    # --- Models -----------------------------------------------------------------
    # "simulated" runs the full graph with a deterministic reasoner (no API key, used in CI and keyless demos).
    llm_mode: Literal["live", "simulated", "auto"] = "auto"
    planner_model: str = "anthropic:claude-sonnet-5-5"
    worker_model: str = "anthropic:claude-sonnet-5-5"
    judge_model: str = "anthropic:claude-haiku-5-5"
    # Cross-vendor verification: every worker step is checked by a model from a *different* vendor.
    checker_model: str = "openai:gpt-5-mini"
    cross_vendor_checks: bool = True
    temperature: float | None = None  # None = provider default (required by current frontier models)

    # --- Policies (Allow / Ask / Forbid) -----------------------------------------
    ask_timeout_s: int = 600  # how long an "Ask" waits for a person before it is auto-discarded

    # --- Loop budgets (Loop Engineering) ---------------------------------------
    max_iterations: int = 3          # plan -> act -> critique cycles
    max_worker_steps: int = 6        # tool calls per worker per iteration
    max_parallel_workers: int = 4
    critic_pass_score: float = 0.75
    run_token_budget: int = 300_000
    run_cost_budget_usd: float = 1.0
    # Service-wide guards for a public demo: spend across all runs in a rolling 24h window, and concurrent runs.
    daily_cost_budget_usd: float = 5.0
    max_active_runs: int = 4
    tool_timeout_s: float = 20.0

    # --- Context Engineering ---------------------------------------------------
    context_token_budget: int = 12_000

    # --- Persistence ------------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./switchyard.db"

    # --- Security ---------------------------------------------------------------
    # comma separated "key:role" pairs. Roles: viewer < operator < admin.
    api_keys: str = "demo-viewer:viewer,demo-operator:operator,dev-admin:admin"
    cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 20
    http_fetch_allowlist: str = "en.wikipedia.org,docs.python.org,langchain-ai.github.io,fastapi.tiangolo.com"

    # --- Observability ----------------------------------------------------------
    otlp_endpoint: str | None = Field(default=None, description="OTLP/HTTP traces endpoint, e.g. Grafana/Honeycomb/Langfuse")
    otlp_headers: str | None = None
    log_level: str = "INFO"

    @property
    def key_roles(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for pair in filter(None, (p.strip() for p in self.api_keys.split(","))):
            key, _, role = pair.partition(":")
            role = role or "viewer"
            # Fail safe: in prod, a well-known placeholder can never hold admin rights, even if someone forgot to change it.
            if self.env == "prod" and role == "admin" and (key in PLACEHOLDER_ADMIN_KEYS or len(key) < 24):
                continue
            out[key] = role
        return out

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowlist(self) -> set[str]:
        return {h.strip().lower() for h in self.http_fetch_allowlist.split(",") if h.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
