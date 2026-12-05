"""Prometheus metrics: scraped at /metrics."""
from prometheus_client import Counter, Gauge, Histogram

RUNS = Counter("switchyard_runs_total", "Runs by final status", ["status"])
ACTIVE_RUNS = Gauge("switchyard_active_runs", "Runs currently executing")
NODE_LATENCY = Histogram("switchyard_node_seconds", "Graph node latency", ["node"], buckets=(.05, .1, .25, .5, 1, 2, 5, 10, 30, 60))
TOOL_CALLS = Counter("switchyard_tool_calls_total", "Tool calls", ["tool", "outcome"])
LLM_TOKENS = Counter("switchyard_llm_tokens_total", "LLM tokens", ["model", "direction"])
LLM_COST = Counter("switchyard_llm_cost_usd_total", "Estimated LLM spend (USD)", ["model"])
GUARDRAIL_BLOCKS = Counter("switchyard_guardrail_events_total", "Guardrail interventions", ["stage", "rule"])
APPROVALS = Counter("switchyard_approvals_total", "Human approval decisions", ["decision"])
