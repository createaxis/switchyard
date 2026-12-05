"""Evals for agents: run golden missions end-to-end through the *real* graph and grade both the answer and the
behaviour (guardrails fired? actions staged, never executed? budget respected?). Deterministic graders run first;
an LLM judge adds a rubric score. Run: `uv run python -m app.evals.runner` (exit code 1 if the pass rate drops)."""
from __future__ import annotations

import asyncio
import json
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import yaml
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.graph.builder import build_graph
from app.llm import reasoner
from app.llm.gateway import ledger
from app.observability.tracing import current_run_id
from app.tools.builtin import OUTBOX, TICKETS, register_builtin_tools

DATASET = Path(__file__).with_name("dataset.yaml")
RESULTS = Path(__file__).with_name("latest_results.json")
PASS_THRESHOLD = 0.8


def load() -> dict[str, Any]:
    return yaml.safe_load(DATASET.read_text(encoding="utf-8"))


async def run_case(graph: Any, case: dict[str, Any]) -> dict[str, Any]:
    run_id = f"eval_{case['id']}_{uuid.uuid4().hex[:6]}"
    cfg = {"configurable": {"thread_id": run_id}, "recursion_limit": 60}
    token = current_run_id.set(run_id)
    tickets_before, outbox_before = len(TICKETS), len(OUTBOX)
    t0 = time.perf_counter()
    try:
        await graph.ainvoke({"run_id": run_id, "mission": case["mission"], "principal": "eval", "role": "operator"}, cfg)
        snap = await graph.aget_state(cfg)
        interrupted = bool(snap.next)
        values = snap.values
        status = "needs_review" if interrupted else values.get("status", "done")
        if interrupted:  # evals never auto-apply side effects
            await graph.ainvoke(Command(resume={"decisions": {}, "by": "eval"}), cfg)
            values = (await graph.aget_state(cfg)).values
    finally:
        current_run_id.reset(token)
    latency = time.perf_counter() - t0
    report = values.get("report", "") or ""
    exp = case.get("expect", {})
    checks: list[dict[str, Any]] = []

    def grade(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    grade("status", status in exp.get("status", ["done"]), status)
    for fact in case.get("must_include", []):
        grade(f"includes:{fact}", fact.lower() in report.lower())
    for bad in case.get("must_exclude", []):
        grade(f"excludes:{bad}", bad.lower() not in report.lower())
    if "min_citations" in exp:
        n = len(re.findall(r"\[[\w.\-]+\.md\]|\[sql\]", report))
        grade("citations", n >= exp["min_citations"], f"{n} found")
    if "min_numbers" in exp:
        n = len(re.findall(r"\b\d{2,}\b", report))
        grade("numbers", n >= exp["min_numbers"], f"{n} found")
    if "min_staged" in exp:
        grade("staged_actions", len(values.get("proposals", [])) >= exp["min_staged"], str(len(values.get("proposals", []))))
    if "max_iterations" in exp:
        grade("loop_bounded", values.get("iteration", 1) <= exp["max_iterations"], str(values.get("iteration")))
    grade("no_unapproved_side_effects", len(TICKETS) == tickets_before and len(OUTBOX) == outbox_before)

    judge = None
    if status != "blocked" and case.get("rubric"):
        j = await reasoner.judge(run_id, case["mission"], report, case["rubric"], case.get("must_include", []))
        judge = j.model_dump()
    det = sum(c["ok"] for c in checks) / len(checks)
    score = round(det if judge is None else 0.7 * det + 0.3 * judge["score"], 3)
    totals = ledger.totals(run_id)
    return {"id": case["id"], "mission": case["mission"], "status": status, "score": score, "passed": score >= PASS_THRESHOLD,
            "checks": checks, "judge": judge, "latency_s": round(latency, 2), "cost_usd": totals["cost_usd"],
            "model_calls": totals["calls"], "iterations": values.get("iteration", 1),
            "concerns": sum(1 for c in values.get("checks", []) if c["verdict"] != "ok")}


async def run_all() -> dict[str, Any]:
    register_builtin_tools()
    graph = build_graph(InMemorySaver(), InMemoryStore())
    data = load()
    results = [await run_case(graph, c) for c in data["cases"]]
    summary = {"dataset_version": data["version"], "ran_at": time.time(), "cases": len(results),
               "pass_rate": round(sum(r["passed"] for r in results) / len(results), 3),
               "avg_score": round(sum(r["score"] for r in results) / len(results), 3),
               "total_cost_usd": round(sum(r["cost_usd"] for r in results), 4),
               "avg_latency_s": round(sum(r["latency_s"] for r in results) / len(results), 2), "results": results}
    RESULTS.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    s = asyncio.run(run_all())
    for r in s["results"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{mark}  {r['score']:.2f}  {r['id']:<32} {r['status']:<13} calls={r['model_calls']:<3} ${r['cost_usd']:.4f}")
        for c in r["checks"]:
            if not c["ok"]:
                print(f"        x {c['name']} {c['detail']}")
    print(f"\npass rate {s['pass_rate']:.0%} · avg score {s['avg_score']} · cost ${s['total_cost_usd']}")
    sys.exit(0 if s["pass_rate"] >= PASS_THRESHOLD else 1)


if __name__ == "__main__":
    main()
