# Postmortem: EU latency regression (October 2026)

## Summary
After v4.2 shipped on 2026-10-06, EU p95 API latency rose from about 210 ms to over 440 ms and error rates tripled. Two SEV2 incidents followed (2026-10-14 API timeouts, 2026-10-27 dashboard failures). Hotfix v4.3 on 2026-11-03 resolved it.

## Root cause
The Frankfurt replica proxy had a fixed pool of 64 connections per node. Peak EU traffic needed about 180, so requests queued.

## Customer impact
Growth-plan customers in the EU were hit hardest: they rely on dashboards during business hours and have no dedicated support channel. Customer success logged a spike of "performance / reliability" cancellations from mid October.

## Follow-ups
1. Load-test residency changes at 3x peak before release (owner: platform).
2. Add a p95 latency SLO alert per region (owner: SRE).
3. Win-back campaign for churned EU Growth customers with a service credit (owner: customer success; needs VP approval).
