"""Permissions: API-key identity -> role -> what the caller (and the agents acting for them) may do."""
from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Header, HTTPException, Query, Request, status

from app.config import get_settings

Role = Literal["viewer", "operator", "admin"]
RANK: dict[str, int] = {"viewer": 0, "operator": 1, "admin": 2}


@dataclass(frozen=True)
class Principal:
    key_id: str
    role: Role

    def can(self, needed: str) -> bool:
        return RANK[self.role] >= RANK[needed]


def principal(x_api_key: str | None = Header(default=None, alias="X-API-Key"),
              api_key: str | None = Query(default=None, description="for EventSource clients that can't set headers")) -> Principal:
    keys = get_settings().key_roles
    x_api_key = x_api_key or api_key
    if x_api_key:
        for key, role in keys.items():
            if hmac.compare_digest(key, x_api_key):  # constant-time
                return Principal(key_id=key[:6] + "…", role=role)  # type: ignore[arg-type]
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown API key")
    return Principal(key_id="anonymous", role="viewer")


def require(role: Role):
    def dep(p: Principal = Depends(principal)) -> Principal:
        if not p.can(role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role '{role}', you are '{p.role}'")
        return p
    return dep


class RateLimiter:
    """Sliding-window limiter per client IP + key, protecting LLM spend on a public demo."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request, p: Principal = Depends(principal)) -> None:
        if p.role == "admin":
            return
        limit = get_settings().rate_limit_per_minute
        ident = f"{request.client.host if request.client else 'na'}:{p.key_id}"
        now = time.monotonic()
        q = self.hits[ident]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Rate limit reached, try again in a minute")
        q.append(now)


rate_limit = RateLimiter()
