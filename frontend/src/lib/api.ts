import type { Meta, ModelCall, RunSummary, Span, Totals } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001").replace(/\/$/, "");
export const DEMO_KEY = process.env.NEXT_PUBLIC_DEMO_KEY ?? "demo-operator";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", "X-API-Key": DEMO_KEY, ...(init.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not json */ }
    throw new ApiError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

export const api = {
  meta: () => req<Meta>("/api/v1/meta"),
  startRun: (mission: string) => req<{ run_id: string }>("/api/v1/runs", { method: "POST", body: JSON.stringify({ mission }) }),
  runs: () => req<RunSummary[]>("/api/v1/runs"),
  run: (id: string) => req<RunSummary & { report: string | null }>(`/api/v1/runs/${id}`),
  review: (id: string, decisions: Record<string, "apply" | "discard">, note?: string) =>
    req<{ status: string }>(`/api/v1/runs/${id}/review`, { method: "POST", body: JSON.stringify({ decisions, note }) }),
  cancel: (id: string) => req<{ cancelled: boolean }>(`/api/v1/runs/${id}/cancel`, { method: "POST" }),
  calls: (id: string) => req<{ totals: Totals; calls: ModelCall[] }>(`/api/v1/runs/${id}/calls`),
  call: (id: string, callId: string) =>
    req<ModelCall & { request: { role: string; content: string; tool_calls?: unknown[]; name?: string }[] }>(`/api/v1/runs/${id}/calls/${callId}`),
  trace: (id: string) => req<Span[]>(`/api/v1/runs/${id}/trace`),
  workspace: (id: string) => req<{ files: { path: string; op: string; content: string; state?: string }[] }>(`/api/v1/runs/${id}/workspace`),
  policies: () => req<{ id: string; tool: string; decision: string; reason: string; when_args_match: string | null }[]>("/api/v1/policies"),
  evals: () => req<EvalSummary>("/api/v1/evals"),
  runEvals: () => req<{ status: string }>("/api/v1/evals/run", { method: "POST" }),
  eventsUrl: (id: string) => `${API_URL}/api/v1/runs/${id}/events?api_key=${encodeURIComponent(DEMO_KEY)}`,
};

export interface EvalResult {
  id: string; mission: string; status: string; score: number; passed: boolean; latency_s: number; cost_usd: number;
  model_calls: number; iterations: number; concerns: number;
  checks: { name: string; ok: boolean; detail: string }[]; judge: { score: number; reasoning: string } | null;
}
export interface EvalSummary {
  dataset_version?: string; ran_at?: number; cases?: number; pass_rate?: number; avg_score?: number;
  total_cost_usd?: number; avg_latency_s?: number; results: EvalResult[];
}
