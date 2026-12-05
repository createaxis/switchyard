"""Observability & Tracing.

OpenTelemetry is the single source of truth. Every graph node, LLM call and tool call is a span carrying GenAI
semantic attributes (gen_ai.*). Two exporters run side by side:
  * OTLP/HTTP (optional): ships spans to any backend (Grafana Tempo, Honeycomb, Langfuse, Jaeger...).
  * RunRecorder (always): keeps each run's spans in memory so the cockpit can draw a live waterfall.
"""
from __future__ import annotations

import contextvars
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode

current_run_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_run_id", default=None)


class RunRecorder(SpanProcessor):
    """Keeps finished spans per run (bounded) and notifies listeners so the UI updates live."""

    def __init__(self, max_spans_per_run: int = 2_000) -> None:
        self._spans: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._max = max_spans_per_run
        self.listeners: list[Callable[[str, dict[str, Any]], None]] = []

    def on_start(self, span: Any, parent_context: Any = None) -> None:  # noqa: D401
        run_id = current_run_id.get()
        if run_id:
            span.set_attribute("switchyard.run_id", run_id)

    def on_end(self, span: ReadableSpan) -> None:
        run_id = (span.attributes or {}).get("switchyard.run_id")
        if not run_id:
            return
        ctx = span.get_span_context()
        parent = span.parent.span_id if span.parent else None
        rec = {
            "span_id": format(ctx.span_id, "016x"),
            "trace_id": format(ctx.trace_id, "032x"),
            "parent_id": format(parent, "016x") if parent else None,
            "name": span.name,
            "kind": (span.attributes or {}).get("switchyard.kind", "internal"),
            "start_ms": span.start_time / 1e6 if span.start_time else 0,
            "end_ms": span.end_time / 1e6 if span.end_time else 0,
            "status": span.status.status_code.name,
            "attributes": {k: v for k, v in (span.attributes or {}).items() if not k.startswith("switchyard.run_id")},
        }
        bucket = self._spans[str(run_id)]
        if len(bucket) < self._max:
            bucket.append(rec)
        for fn in self.listeners:
            fn(str(run_id), rec)

    def spans(self, run_id: str) -> list[dict[str, Any]]:
        return sorted(self._spans.get(run_id, []), key=lambda s: s["start_ms"])

    def shutdown(self) -> None:  # pragma: no cover
        return None

    def force_flush(self, timeout_millis: int = 30_000) -> bool:  # pragma: no cover
        return True


recorder = RunRecorder()
_tracer: trace.Tracer | None = None


def setup_tracing(service_name: str, otlp_endpoint: str | None, otlp_headers: str | None) -> None:
    global _tracer
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(recorder)
    if otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        headers = dict(h.split("=", 1) for h in otlp_headers.split(",")) if otlp_headers else None
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint, headers=headers)))
    trace.set_tracer_provider(provider)
    _tracer = provider.get_tracer("switchyard")


def tracer() -> trace.Tracer:
    global _tracer
    if _tracer is None:
        setup_tracing("switchyard-runtime", None, None)
    assert _tracer is not None
    return _tracer


@contextmanager
def span(name: str, kind: str = "internal", **attrs: Any) -> Iterator[trace.Span]:
    """Start a span; exceptions mark it as ERROR and re-raise."""
    t0 = time.perf_counter()
    with tracer().start_as_current_span(name) as s:
        s.set_attribute("switchyard.kind", kind)
        for k, v in attrs.items():
            if v is not None:
                s.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
        try:
            yield s
        except Exception as exc:
            s.set_status(Status(StatusCode.ERROR, str(exc)[:200]))
            s.record_exception(exc)
            raise
        finally:
            s.set_attribute("switchyard.duration_ms", round((time.perf_counter() - t0) * 1000, 2))
