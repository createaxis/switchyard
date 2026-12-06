export type Verdict = "ok" | "concern" | "reject";

export interface ModelInfo { model: string; vendor: string; live: boolean; note: string }
export interface Concept { id: string; title: string; where: string; how: string }
export interface AgentInfo { name: string; title: string; role: string; tools: string[]; color: string; model: string }
export interface ToolInfo { name: string; description: string; risk: "read" | "write" | "external"; min_role: string; requires_approval: boolean }

export interface Meta {
  harness_version: string;
  mode: "live" | "simulated";
  models: { worker: ModelInfo; checker: ModelInfo; planner: ModelInfo; judge: ModelInfo };
  budgets: Record<string, number>;
  agents: AgentInfo[];
  tools: ToolInfo[];
  concepts: Concept[];
  story?: string;
  presets: { label: string; mission: string }[];
}

export interface Totals { calls: number; input_tokens: number; output_tokens: number; cost_usd: number; by_vendor: Record<string, number> }

export interface ModelCall {
  id: string; agent: string; purpose: string; model: string; vendor: string; live: boolean;
  input_tokens: number; output_tokens: number; cost_usd: number; latency_ms: number; response: string;
  tool_calls: { name: string; args: Record<string, unknown> }[]; ts: number;
}

export interface Proposal { id: string; tool: string; args: Record<string, unknown>; risk: string; policy: { decision: string; rule: string; reason: string } }
export interface Check { agent: string; task: string; tool: string; verdict: Verdict; note: string; checker: string; worker: string }
export interface Finding { agent: string; task: string; objective: string; summary: string; iteration: number; steps: number }
export interface Critique { coverage: number; grounding: number; actionability: number; gaps: string[]; verdict: "pass" | "revise"; score: number; iteration: number }
export interface PlanTask { id: string; agent: "researcher" | "analyst" | "strategist"; objective: string; success_criteria: string }
export interface Span { span_id: string; parent_id: string | null; name: string; kind: string; start_ms: number; end_ms: number; status: string; attributes: Record<string, unknown> }
export interface GuardFinding { rule: string; severity: "info" | "warn" | "block"; detail: string }
export interface ContextManifest { budget: number; used: number; included: { name: string; tokens: number; mode: string; original_tokens?: number }[]; dropped: { name: string; tokens: number }[] }

export interface RunEvent { type: string; seq?: number; ts: number; [k: string]: unknown }

export type RunStatus = "idle" | "queued" | "running" | "needs_review" | "done" | "blocked" | "failed" | "cancelled";

export interface RunSummary { id: string; mission: string; status: RunStatus; created_at: number; summary: Partial<Totals> & { score?: number; iterations?: number; concerns?: number; staged?: number } }
