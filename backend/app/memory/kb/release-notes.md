# Release notes

## v4.1 (2026-08-18)
Usage-based billing enters beta for Growth customers. The dashboard was redesigned with saved views.

## v4.2 (2026-10-06)
Data residency for the EU: all EU read traffic is routed through a new Frankfurt replica proxy so customer data stays in-region. Adds an immutable audit log. Known risk noted in the change review: the proxy uses a fixed connection pool of 64 per node.

## v4.3 (2026-11-03)
Hotfix for the EU replica proxy: connection pooling is now adaptive (64 to 512) and idle connections are recycled. EU p95 latency is back to its September baseline.
