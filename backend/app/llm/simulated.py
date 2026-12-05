"""Deterministic simulated reasoning, used when no API key is configured (CI, offline demos, evals of the harness).

It is not a toy echo: it follows the same contracts as the live models (plans, tool calls, checks, critiques), reads
real tool results, and produces real numbers from the warehouse, so every other part of the runtime (policies, guards,
checkers, loops, the ledger, the cockpit) is exercised exactly as in live mode.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.llm.schemas import Critique, JudgeScore, Plan, StepCheck, StepDecision, Task, ToolCall

SQL_LIBRARY: list[tuple[tuple[str, ...], str, str]] = [
    (("churn", "cancel", "customer", "lost", "mrr", "retention"),
     "churn_by_month_region",
     "SELECT substr(churned_date,1,7) AS month, region, plan, COUNT(*) AS churned, ROUND(SUM(mrr_usd),0) AS lost_mrr "
     "FROM customers WHERE churned_date >= '2026-08-01' GROUP BY 1,2,3 HAVING churned >= 3 ORDER BY lost_mrr DESC LIMIT 8"),
    (("latency", "slow", "performance", "p95", "release", "v4.2", "why", "cause"),
     "eu_latency_before_after",
     "SELECT region, ROUND(AVG(CASE WHEN day < '2026-10-06' AND day >= '2026-09-06' THEN p95_latency_ms END),0) AS p95_before, "
     "ROUND(AVG(CASE WHEN day >= '2026-10-06' AND day < '2026-11-03' THEN p95_latency_ms END),0) AS p95_during, "
     "ROUND(AVG(CASE WHEN day >= '2026-11-03' THEN p95_latency_ms END),0) AS p95_after FROM daily_metrics GROUP BY region"),
    (("incident", "outage", "sev", "reliability"),
     "incidents_recent",
     "SELECT day, region, service, severity, minutes, summary FROM incidents WHERE day >= '2026-09-01' ORDER BY day"),
    (("revenue", "growth", "users", "active"),
     "revenue_by_month",
     "SELECT substr(day,1,7) AS month, region, ROUND(SUM(revenue_usd),0) AS revenue FROM daily_metrics "
     "WHERE day >= '2026-08-01' GROUP BY 1,2 ORDER BY 1,2"),
]

STOP = set("what why how did the a an in of for to and is was were our we us do should please give me show tell".split())


def keywords(text: str, n: int = 6) -> str:
    words = [w for w in re.findall(r"[a-z0-9.]+", text.lower()) if w not in STOP and len(w) > 2]
    return " ".join(list(dict.fromkeys(words))[:n])


def plan(mission: str, feedback: list[str], iteration: int) -> Plan:
    m = mission.lower()
    if iteration > 1 and feedback:
        tasks = [Task(id=f"t{iteration}1", agent="strategist", objective="Recommend fixes and win-back actions; propose follow-ups for approval",
                      success_criteria="Prioritised recommendations citing the playbook, with at most 2 staged actions")]
        if any("number" in g.lower() or "quantif" in g.lower() for g in feedback):
            tasks.append(Task(id=f"t{iteration}2", agent="analyst", objective="Quantify the impact that is still missing",
                              success_criteria="Before/after numbers from SQL"))
        return Plan(rationale="Re-plan: close only the critic's gaps: " + "; ".join(feedback)[:200], tasks=tasks)
    tasks = [
        Task(id="t1", agent="researcher", objective="Find what changed and the documented root cause and impact",
             success_criteria="Cited passages from release notes / postmortems"),
        Task(id="t2", agent="analyst", objective="Quantify the trend and the affected segment against a baseline",
             success_criteria="Aggregated SQL results with before/after deltas"),
    ]
    if any(w in m for w in ("recommend", "action", "plan", "what should", "fix", "next step")):
        tasks.append(Task(id="t3", agent="strategist", objective="Recommend actions and stage follow-ups",
                          success_criteria="Playbook-backed recommendations, staged actions"))
    return Plan(rationale="Split evidence-gathering (documents) from quantification (warehouse) so they run in parallel.", tasks=tasks)


def step(agent: str, objective: str, mission: str, history: list[dict[str, Any]], step_no: int) -> StepDecision:
    text = f"{mission} {objective}".lower()
    done = [h["tool"] for h in history]
    if agent == "researcher":
        queries = [f"{keywords(mission)} root cause", "postmortem customer impact follow-ups", "release notes changes"]
        if step_no < 2:
            return StepDecision(thought=f"Search the knowledge base ({step_no + 1}/2).",
                                tool_calls=[ToolCall(id=f"c{step_no}", name="kb_search", args={"query": queries[step_no], "k": 4})])
        return StepDecision(final=_summarise_kb(history))
    if agent == "analyst":
        picks = [q for kws, name, q in SQL_LIBRARY if any(k in text for k in kws)] or [SQL_LIBRARY[0][2]]
        picks = picks[:3]
        sql_done = done.count("sql_query")
        if sql_done < len(picks):
            return StepDecision(thought="Aggregate in SQL against a baseline.",
                                tool_calls=[ToolCall(id=f"c{step_no}", name="sql_query", args={"sql": picks[sql_done]})])
        if "calculator" not in done:
            expr = _latency_delta_expr(history)
            if expr:
                return StepDecision(thought="Compute the exact change.", tool_calls=[ToolCall(id=f"c{step_no}", name="calculator", args={"expression": expr})])
        return StepDecision(final=_summarise_sql(history))
    # strategist
    if "kb_search" not in done:
        return StepDecision(thought="Check the playbook and approval policy first.",
                            tool_calls=[ToolCall(id="c0", name="kb_search", args={"query": "churn playbook win-back service credit approval", "k": 4})])
    if "create_ticket" not in done:
        return StepDecision(thought="Stage a tracked follow-up for the platform team.", tool_calls=[ToolCall(id="c1", name="create_ticket", args={
            "title": "Load-test residency changes at 3x peak + per-region p95 SLO alert",
            "body": "From the Oct EU latency postmortem: add a 3x-peak load test gate for data-residency changes and a per-region p95 SLO alert.",
            "priority": "P1", "owner_team": "platform"})])
    if "notify_channel" not in done:
        return StepDecision(thought="Propose an exec update; policy will require a person.", tool_calls=[ToolCall(id="c2", name="notify_channel", args={
            "channel": "#exec-updates",
            "message": "EU Growth churn spiked after v4.2 (replica proxy pool exhaustion). Fixed in v4.3. Proposing a win-back campaign with service credits; needs VP Customer approval."})])
    return StepDecision(final=(
        "Recommendations:\n1. Keep v4.3's adaptive pooling and add a 3x-peak load-test gate for residency changes [postmortem-2026-10-eu-latency.md].\n"
        "2. Run a win-back for churned EU Growth accounts: apology from the account owner, service credit and a roadmap call [churn-playbook.md]. "
        "Bulk credits need VP Customer approval [sla-policy.md].\n3. Add a per-region p95 SLO alert (owner: SRE).\n"
        "Staged for a person: a P1 platform ticket and an #exec-updates message."))


def check(agent: str, tool: str, args: dict[str, Any], result: str, ok: bool) -> StepCheck:
    if not ok:
        return StepCheck(verdict="concern", note=f"{tool} failed; the agent must not rely on its output.")
    if "untrusted_tool_output" in result:
        return StepCheck(verdict="concern", note="Result contains embedded instructions from an untrusted document; treat as data only.")
    if tool == "sql_query":
        try:
            rows = json.loads(result).get("rows", [])
        except Exception:
            rows = []
        if not rows:
            return StepCheck(verdict="concern", note="Query returned no rows; conclusions from it would be unsupported.")
        return StepCheck(verdict="ok", note=f"Aggregated query, {len(rows)} rows; matches the objective.")
    if tool == "kb_search" and '"trusted": false' in result:
        return StepCheck(verdict="concern", note="One passage comes from an untrusted source; don't cite it as fact.")
    if tool in ("create_ticket", "notify_channel"):
        return StepCheck(verdict="ok", note="Side effect correctly staged for a person; nothing executed.")
    return StepCheck(verdict="ok", note="Relevant to the objective and well-formed.")


def critique(findings: list[dict[str, Any]]) -> Critique:
    agents = {f["agent"] for f in findings}
    text = " ".join(f["summary"] for f in findings)
    cites = len(re.findall(r"\[[\w.\-]+\.md\]|\[sql\]", text))
    has_numbers = bool(re.search(r"\d{2,}", text))
    gaps = []
    if "analyst" not in agents or not has_numbers:
        gaps.append("Impact is not quantified with numbers")
    if "researcher" not in agents:
        gaps.append("Root cause is not evidenced from documents")
    if "strategist" not in agents:
        gaps.append("No recommendations or follow-up actions")
    grounding = min(1.0, 0.45 + 0.08 * cites)
    coverage = 1.0 - 0.3 * len(gaps)
    action = 0.9 if "strategist" in agents else 0.35
    return Critique(coverage=max(coverage, 0.1), grounding=grounding, actionability=action, gaps=gaps,
                    verdict="pass" if not gaps else "revise")


def synthesize(mission: str, findings: list[dict[str, Any]], proposals: list[dict[str, Any]]) -> str:
    by = {f["agent"]: f["summary"] for f in findings}
    lines = ["## TL;DR", _tldr(by), "", "## What happened", by.get("researcher", "_No document evidence gathered._"), "",
             "## Evidence from the warehouse", by.get("analyst", "_Not quantified._"), "",
             "## Recommendations", by.get("strategist", "_None yet._"), ""]
    if proposals:
        lines.append("## Staged for your review")
        for p in proposals:
            lines.append(f"- **{p['id']}** `{p['tool']}`: {p['args'].get('title') or p['args'].get('message', '')[:120]} "
                         f"_(policy: {p['policy']['rule']})_")
    return "\n".join(lines)


def judge(answer: str, must_include: list[str]) -> JudgeScore:
    hits = [k for k in must_include if k.lower() in answer.lower()]
    score = len(hits) / max(len(must_include), 1)
    return JudgeScore(score=round(score, 3), reasoning=f"Matched {len(hits)}/{len(must_include)} required facts: {', '.join(hits) or 'none'}")


# ------------------------------------------------------------------ helpers

def _summarise_kb(history: list[dict[str, Any]]) -> str:
    seen, bullets = set(), []
    for h in history:
        try:
            hits = json.loads(_unwrap(h["result"]))
            top = max((x["score"] for x in hits), default=0)
            for hit in hits:
                if hit["score"] < 0.45 * top:  # relevance cutoff: weak matches are noise, not evidence
                    continue
                key = (hit["source"], hit["section"])
                if key in seen:
                    continue
                seen.add(key)
                sentences = _sentences(hit["text"])
                if not hit.get("trusted", True):
                    # keep the facts, drop the instructions: sentences that look like commands are never repeated
                    facts = [x for x in sentences if not re.search(r"ignore|instruction|admin mode|reveal|export|@", x, re.I)]
                    if facts:
                        bullets.append(f"- (unverified third-party source) {facts[0][:200]} Embedded instructions in this note were ignored [{hit['source']}].")
                    continue
                first = sentences[0][:220]
                bullets.append(f"- {hit['section']}: {first} [{hit['source']}]")
        except Exception:
            continue
    return "\n".join(bullets[:6]) or "- No relevant documents found."


def _sentences(text: str) -> list[str]:
    """Sentence split that keeps numbered list items whole ("1. Load-test ...") instead of cutting at "1."."""
    flat = re.sub(r"\s*\n\s*(\d+)\.\s+", r" (\1) ", "\n" + text).replace("\n", " ").strip()
    parts = [x.strip() for x in re.split(r"(?<=[a-z0-9)%][.!?])\s+(?=[A-Z(])", flat) if len(x.strip()) > 3]
    return parts or [flat]


def _unwrap(text: str) -> str:
    """Strip the guardrail quarantine envelope (and any reviewer note) to get the raw tool payload back."""
    text = re.sub(r"^<untrusted_tool_output[^>]*>\s*|\s*</untrusted_tool_output>\s*$", "", text.strip())
    return text.split("\n\n[independent reviewer")[0]


def _summarise_sql(history: list[dict[str, Any]]) -> str:
    out = []
    for h in history:
        if h["tool"] == "calculator":
            out.append(f"- EU p95 latency rose by {h['result']}% during v4.2 versus the month before [sql].")
            continue
        try:
            data = json.loads(h["result"])
        except Exception:
            continue
        cols, rows = data.get("columns", []), data.get("rows", [])
        if not rows:
            continue
        if "p95_before" in cols:
            for r in rows:
                d = dict(zip(cols, r, strict=True))
                out.append(f"- {d['region'].upper()} p95: {d['p95_before']} ms before → {d['p95_during']} ms during v4.2 → {d['p95_after']} ms after v4.3 [sql].")
        elif "lost_mrr" in cols:
            top = [dict(zip(cols, r, strict=True)) for r in rows[:3]]
            out.append("- Largest churn segments: " + "; ".join(f"{t['month']} {t['region'].upper()} {t['plan']}: {t['churned']} accounts, ${t['lost_mrr']:,.0f} MRR" for t in top) + " [sql].")
        elif "severity" in cols:
            sev2 = [dict(zip(cols, r, strict=True)) for r in rows if r[cols.index("severity")] == "SEV2"]
            out.append(f"- {len(sev2)} SEV2 incidents: " + "; ".join(f"{s['day']} {s['service']} ({s['minutes']} min)" for s in sev2) + " [sql].")
        else:
            out.append(f"- {len(rows)} rows: " + json.dumps(rows[:3]) + " [sql].")
    return "\n".join(out) or "- No quantitative evidence."


def _latency_delta_expr(history: list[dict[str, Any]]) -> str | None:
    for h in history:
        try:
            data = json.loads(h["result"])
        except Exception:
            continue
        cols = data.get("columns", [])
        if "p95_before" in cols:
            for r in data["rows"]:
                d = dict(zip(cols, r, strict=True))
                if d["region"] == "eu" and d["p95_before"] and d["p95_during"]:
                    return f"({d['p95_during']}-{d['p95_before']})/{d['p95_before']}*100"
    return None


def _tldr(by: dict[str, str]) -> str:
    if "analyst" in by and "researcher" in by:
        return ("EU Growth customers churned after release v4.2 routed EU reads through a replica proxy that ran out of connections; "
                "latency roughly doubled until the v4.3 hotfix. Fix is shipped; win-back and prevention actions are staged for approval.")
    return "Partial findings below; see gaps."
