"""A deterministic demo warehouse for 'Northwind Cloud' (fictional SaaS), rebuilt at startup.

It contains a real story for agents to uncover: release v4.2 (2026-10-06) added an EU database replica hop, p95 latency
in EU roughly doubled, two incidents followed, and churn among EU Growth-plan customers spiked in October.
"""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DATA_VERSION = 1  # bump when the generator changes; the file is deterministic (seed 42)
DB_PATH = Path(__file__).with_name(f"northwind-v{DATA_VERSION}.sqlite")

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, plan TEXT, region TEXT, mrr_usd REAL, signup_date TEXT, churned_date TEXT, churn_reason TEXT);
CREATE TABLE daily_metrics (day TEXT, region TEXT, active_users INTEGER, revenue_usd REAL, p95_latency_ms REAL, error_rate REAL, PRIMARY KEY(day, region));
CREATE TABLE incidents (id INTEGER PRIMARY KEY, day TEXT, region TEXT, service TEXT, severity TEXT, minutes INTEGER, summary TEXT);
CREATE TABLE releases (version TEXT PRIMARY KEY, day TEXT, notes TEXT);
"""

PLANS = {"Starter": 49, "Growth": 299, "Enterprise": 2400}
REGIONS = ["us", "eu", "apac"]
REASONS_NORMAL = ["budget", "switched to competitor", "project ended", "missing feature"]


def build(path: Path = DB_PATH) -> Path:
    if path.exists():  # deterministic: same version => same data, and open read-only handles stay valid
        return path
    rng = random.Random(42)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)

    start, end = date(2026, 6, 1), date(2026, 11, 30)
    release_day = date(2026, 10, 6)
    fix_day = date(2026, 11, 3)

    con.executemany("INSERT INTO releases VALUES (?,?,?)", [
        ("v4.1", "2026-08-18", "Usage-based billing beta; dashboard redesign."),
        ("v4.2", "2026-10-06", "Data residency: EU reads now routed through a Frankfurt replica proxy; new audit log."),
        ("v4.3", "2026-11-03", "Hotfix: EU replica proxy connection pooling; p95 regression resolved."),
    ])

    rows = []
    d = start
    while d <= end:
        for region in REGIONS:
            base_users = {"us": 5200, "eu": 3100, "apac": 1400}[region]
            growth = 1 + (d - start).days * 0.0012
            latency = {"us": 180, "eu": 210, "apac": 260}[region] + rng.gauss(0, 12)
            err = 0.004 + abs(rng.gauss(0, 0.0012))
            if region == "eu" and release_day <= d < fix_day:
                latency *= 2.1
                err *= 3.2
            users = int(base_users * growth * (0.97 if region == "eu" and d >= release_day + timedelta(days=10) else 1) + rng.gauss(0, 40))
            rows.append((d.isoformat(), region, users, round(users * 0.92 + rng.gauss(0, 60), 2), round(latency, 1), round(err, 4)))
        d += timedelta(days=1)
    con.executemany("INSERT INTO daily_metrics VALUES (?,?,?,?,?,?)", rows)

    con.executemany("INSERT INTO incidents (day, region, service, severity, minutes, summary) VALUES (?,?,?,?,?,?)", [
        ("2026-07-22", "us", "billing", "SEV3", 25, "Invoice emails delayed by queue backlog."),
        ("2026-09-02", "apac", "auth", "SEV3", 18, "SSO login errors for one IdP."),
        ("2026-10-14", "eu", "api", "SEV2", 95, "EU API timeouts; replica proxy saturating connections."),
        ("2026-10-27", "eu", "dashboard", "SEV2", 140, "EU dashboards slow/failing during peak hours."),
        ("2026-11-12", "us", "search", "SEV3", 30, "Search index lag after deploy."),
    ])

    customers = []
    for i in range(1, 901):
        region = rng.choices(REGIONS, weights=[5, 3, 1.5])[0]
        plan = rng.choices(list(PLANS), weights=[6, 3, 1])[0]
        signup = start - timedelta(days=rng.randint(30, 700))
        churned, reason = None, None
        p = 0.012
        month_roll = rng.random()
        churn_day = start + timedelta(days=rng.randint(0, (end - start).days))
        if region == "eu" and plan == "Growth" and date(2026, 10, 8) <= churn_day <= date(2026, 11, 10):
            p = 0.33
        if month_roll < p * 6:
            churned = churn_day.isoformat()
            reason = "performance / reliability" if p > 0.1 and rng.random() < 0.75 else rng.choice(REASONS_NORMAL)
        mrr = PLANS[plan] * (1 + rng.random() * 0.4)
        customers.append((i, f"Customer {i:04d}", plan, region, round(mrr, 2), signup.isoformat(), churned, reason))
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?)", customers)
    con.commit()
    con.close()
    tmp.replace(path)  # atomic publish
    return path


def connect_readonly(path: Path = DB_PATH) -> sqlite3.Connection:
    if not path.exists():
        build(path)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
    con.execute("PRAGMA query_only = ON")
    return con


def schema_description() -> str:
    return (
        "customers(id, name, plan[Starter|Growth|Enterprise], region[us|eu|apac], mrr_usd, signup_date, churned_date NULL=active, churn_reason)\n"
        "daily_metrics(day, region, active_users, revenue_usd, p95_latency_ms, error_rate)  -- 2026-06-01..2026-11-30\n"
        "incidents(id, day, region, service, severity[SEV1-3], minutes, summary)\n"
        "releases(version, day, notes)\n"
        "Dates are ISO strings; use substr(day,1,7) for month."
    )
