"use client";

import { useEffect, useReducer, useRef } from "react";
import { api } from "@/lib/api";
import type {
  Check, ContextManifest, Critique, Finding, GuardFinding, ModelCall, PlanTask, Proposal, RunEvent, RunStatus, Span, Totals,
} from "@/lib/types";

export type NodeState = "idle" | "active" | "done" | "error";

export interface TimelineItem {
  id: string;
  kind: "plan" | "step" | "tool" | "check" | "finding" | "critique" | "loop" | "guard" | "memory" | "review" | "applied" | "system";
  agent?: string;
  ts: number;
  data: Record<string, unknown>;
}

export interface RunView {
  runId: string | null;
  status: RunStatus;
  iteration: number;
  nodes: Record<string, NodeState>;
  plans: { rationale: string; iteration: number; tasks: PlanTask[] }[];
  timeline: TimelineItem[];
  checks: Check[];
  findings: Finding[];
  critiques: Critique[];
  proposals: Proposal[];
  guard: { stage: string; allowed: boolean; findings: GuardFinding[] }[];
  contexts: { agent: string; task?: string; manifest: ContextManifest }[];
  calls: ModelCall[];
  totals: Totals;
  spans: Span[];
  report: string;
  applied: { id: string; tool: string; status: string; result?: string }[];
  memory: { op: string; items: { text: string; kind?: string }[] }[];
  error?: string;
  connected: boolean;
}

const EMPTY_TOTALS: Totals = { calls: 0, input_tokens: 0, output_tokens: 0, cost_usd: 0, by_vendor: {} };

export const initialRun = (runId: string | null = null): RunView => ({
  runId, status: runId ? "queued" : "idle", iteration: 1, nodes: {}, plans: [], timeline: [], checks: [], findings: [],
  critiques: [], proposals: [], guard: [], contexts: [], calls: [], totals: EMPTY_TOTALS, spans: [], report: "", applied: [],
  memory: [], connected: false,
});

const nodeKey = (label: string) => (label.startsWith("worker:") ? label.slice(7) : label);
let uid = 0;
const item = (kind: TimelineItem["kind"], e: RunEvent, agent?: string): TimelineItem => ({ id: `${e.seq ?? "x"}-${uid++}`, kind, agent, ts: e.ts, data: e });

type Action = { type: "event"; e: RunEvent } | { type: "reset"; runId: string | null } | { type: "connected"; v: boolean };

function reducer(s: RunView, a: Action): RunView {
  if (a.type === "reset") return initialRun(a.runId);
  if (a.type === "connected") return { ...s, connected: a.v };
  const e = a.e;
  switch (e.type) {
    case "run_start":
      return { ...s, status: "running" };
    case "run_resume":
      return { ...s, status: "running", timeline: [...s.timeline, item("system", { ...e, text: "Resumed after review" })] };
    case "node_start": {
      const k = nodeKey(String(e.label));
      return { ...s, nodes: { ...s.nodes, [k]: "active" } };
    }
    case "node_end": {
      const k = nodeKey(String(e.label));
      return { ...s, nodes: { ...s.nodes, [k]: "done" } };
    }
    case "guardrail":
      return { ...s, guard: [...s.guard, { stage: String(e.stage), allowed: Boolean(e.allowed), findings: (e.findings as GuardFinding[]) ?? [] }],
        timeline: (e.findings as GuardFinding[])?.length ? [...s.timeline, item("guard", e)] : s.timeline };
    case "memory":
      return { ...s, memory: [...s.memory, { op: String(e.op), items: (e.items as { text: string }[]) ?? [] }],
        timeline: (e.items as unknown[])?.length ? [...s.timeline, item("memory", e)] : s.timeline };
    case "context":
      return { ...s, contexts: [...s.contexts, { agent: String(e.agent), task: e.task as string | undefined, manifest: e.manifest as ContextManifest }] };
    case "plan": {
      const plan = e.plan as RunView["plans"][number];
      return { ...s, plans: [...s.plans, plan], iteration: plan.iteration, timeline: [...s.timeline, item("plan", e)] };
    }
    case "agent_step":
      return { ...s, timeline: [...s.timeline, item("step", e, String(e.agent))] };
    case "tool":
      return { ...s, timeline: [...s.timeline, item("tool", e, String(e.agent))] };
    case "check":
      return { ...s, checks: [...s.checks, e as unknown as Check], timeline: [...s.timeline, item("check", e, String(e.agent))] };
    case "finding":
      return { ...s, findings: [...s.findings, e as unknown as Finding], timeline: [...s.timeline, item("finding", e, String(e.agent))] };
    case "critique":
      return { ...s, critiques: [...s.critiques, e as unknown as Critique], timeline: [...s.timeline, item("critique", e, "critic")] };
    case "loop":
      return { ...s, iteration: Number(e.iteration), timeline: [...s.timeline, item("loop", e)],
        nodes: { ...s.nodes, researcher: "idle", analyst: "idle", strategist: "idle", critic: "idle" } };
    case "model_call":
      return { ...s, calls: s.calls.some((c) => c.id === (e.call as ModelCall).id) ? s.calls : [...s.calls, e.call as ModelCall], totals: e.totals as Totals };
    case "span":
      return { ...s, spans: [...s.spans, e.span as Span] };
    case "token":
      return { ...s, report: s.report + String(e.text) };
    case "review_required":
      return { ...s, status: "needs_review", proposals: e.proposals as Proposal[], report: (e.report as string) || s.report,
        timeline: [...s.timeline, item("review", e)], nodes: { ...s.nodes, review: "active" } };
    case "review_decision":
      return { ...s, timeline: [...s.timeline, item("system", { ...e, text: `Decision recorded by ${e.by}` })] };
    case "applied":
      return { ...s, applied: e.items as RunView["applied"], timeline: [...s.timeline, item("applied", e)] };
    case "paused":
      return { ...s, status: "needs_review" };
    case "run_end": {
      const status = String(e.status) as RunStatus;
      const nodes = Object.fromEntries(Object.entries(s.nodes).map(([k, v]) => [k, v === "active" ? (status === "done" ? "done" : "error") : v]));
      return { ...s, status, nodes, report: (e.report as string) || s.report, error: e.error as string | undefined };
    }
    default:
      return s;
  }
}

export function useRun(runId: string | null) {
  const [state, dispatch] = useReducer(reducer, initialRun(runId));
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    dispatch({ type: "reset", runId });
    if (!runId) return;
    const es = new EventSource(api.eventsUrl(runId));
    esRef.current = es;
    es.onopen = () => dispatch({ type: "connected", v: true });
    es.onerror = () => dispatch({ type: "connected", v: false });
    es.onmessage = (m) => {
      try {
        const e = JSON.parse(m.data) as RunEvent;
        dispatch({ type: "event", e });
        if (e.type === "run_end") es.close();
      } catch { /* ignore malformed */ }
    };
    return () => es.close();
  }, [runId]);

  return state;
}
