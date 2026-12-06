"use client";

import { ArrowLeftRight, Ban, Database, Gauge, ShieldCheck, Square } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { AgentGraph } from "@/components/cockpit/agent-graph";
import { ContextPanel, Ledger, Meter, ReportView, ReviewPanel, TraceWaterfall } from "@/components/cockpit/panels";
import { Timeline } from "@/components/cockpit/timeline";
import { Nav, Pill, StatusChip, compact, usd } from "@/components/site/brand";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useRun } from "@/hooks/use-run";
import { api } from "@/lib/api";
import type { Meta } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function CockpitPage() {
  return (
    <Suspense>
      <Cockpit />
    </Suspense>
  );
}

function Cockpit() {
  const params = useSearchParams();
  const router = useRouter();
  const runId = params.get("run");
  const run = useRun(runId);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaErr, setMetaErr] = useState<string | null>(null);
  const [mission, setMission] = useState("Why did more customers cancel in October, and what should we do about it?");
  const [starting, setStarting] = useState(false);
  const [tabChoice, setTab] = useState<string | null>(null); // null = follow the run automatically

  useEffect(() => {
    api.meta().then(setMeta).catch((e) => setMetaErr(String(e)));
  }, []);

  const finished = run.status === "needs_review" || run.status === "done";
  const tab = tabChoice ?? (finished && run.report ? "answer" : "timeline");

  const start = async () => {
    setStarting(true);
    try {
      const { run_id } = await api.startRun(mission);
      setTab(null);
      router.replace(`/cockpit?run=${run_id}`);
    } catch (e) {
      toast.error(String(e));
    } finally {
      setStarting(false);
    }
  };

  const checkCounts = useMemo(() => {
    const by: Record<string, number> = {};
    for (const c of run.checks) by[c.agent] = (by[c.agent] ?? 0) + 1;
    return by;
  }, [run.checks]);
  const verdicts = useMemo(() => ({
    ok: run.checks.filter((c) => c.verdict === "ok").length,
    concern: run.checks.filter((c) => c.verdict === "concern").length,
    reject: run.checks.filter((c) => c.verdict === "reject").length,
  }), [run.checks]);
  const guardHits = run.guard.reduce((n, g) => n + g.findings.length, 0);
  const lastCritique = run.critiques.at(-1);
  const running = run.status === "running" || run.status === "queued";
  const b = meta?.budgets;

  return (
    <div className="min-h-dvh bg-[radial-gradient(1200px_500px_at_80%_-10%,#e4ecfd_0%,transparent_60%),radial-gradient(900px_400px_at_0%_0%,#f3f1ff_0%,transparent_60%)] pb-16 pt-3">
      <Nav tone="light" />
      <div className="mx-auto mt-6 grid max-w-[1560px] gap-5 px-4 sm:px-6 xl:grid-cols-[340px_minmax(0,1fr)_350px]">
        {/* ───────── left: mission & controls ───────── */}
        <aside className="space-y-5">
          <section className="surface p-5">
            <div className="eyebrow">Mission</div>
            <h1 className="mt-2 text-[26px] font-light leading-tight tracking-tight">What should the <span className="font-accent">agents</span> work on?</h1>
            {meta?.story && <p className="mt-2 text-[12.5px] leading-relaxed text-ink-600">{meta.story}</p>}
            <Textarea value={mission} onChange={(e) => setMission(e.target.value)} rows={4}
              className="mt-4 resize-none rounded-xl border-border bg-[#fafbff] text-[14px] leading-relaxed focus-visible:ring-iris-200" />
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(meta?.presets ?? []).map((p) => (
                <button key={p.label} onClick={() => setMission(p.mission)} title={p.mission}
                  className={cn("rounded-full border px-3 py-1 text-left text-[12px] font-medium transition-colors hover:border-iris-300 hover:bg-iris-50",
                    mission === p.mission ? "border-iris-300 bg-iris-50 text-iris-700" : "border-border text-ink-600")}>
                  {p.label}
                </button>
              ))}
            </div>
            <div className="mt-5 flex items-center gap-2">
              <Pill variant="brand" onClick={start} disabled={starting || running || mission.trim().length < 3} className="flex-1 justify-between">
                {starting ? "Starting…" : running ? "Running…" : "Run mission"}
              </Pill>
              {running && runId && (
                <button onClick={() => api.cancel(runId).then(() => toast("Cancel requested"))} title="Kill switch"
                  className="grid size-11 place-items-center rounded-full border border-border bg-white text-rose hover:bg-[#fff0f2]"><Square className="size-4" /></button>
              )}
            </div>
            {metaErr && <p className="mt-3 rounded-lg bg-[#fff0f2] p-2.5 text-[12px] text-rose">Can&apos;t reach the runtime API. Is the backend running? ({metaErr})</p>}
          </section>

          <section className="surface p-5">
            <div className="flex items-center justify-between">
              <div className="eyebrow">Cross-vendor checks</div>
              {meta && <span className={cn("chip", meta.mode === "live" ? "chip-mint" : "chip-amber")}>{meta.mode}</span>}
            </div>
            <div className="mt-4 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
              <ModelCard role="Worker" m={meta?.models.worker} tone="bg-sphere" />
              <ArrowLeftRight className="size-4 text-ink-400" />
              <ModelCard role="Checker" m={meta?.models.checker} tone="bg-sphere-aqua" />
            </div>
            {meta?.models.checker.note && <p className="mt-3 text-[11.5px] leading-relaxed text-ink-400">{meta.models.checker.note}</p>}
            <div className="mt-4 grid grid-cols-3 gap-2 text-center">
              <Count n={verdicts.ok} label="ok" cls="text-mint" />
              <Count n={verdicts.concern} label="concern" cls="text-amber" />
              <Count n={verdicts.reject} label="reject" cls="text-rose" />
            </div>
          </section>

          <section className="surface space-y-4 p-5">
            <div className="flex items-center gap-2"><Gauge className="size-4 text-iris-500" /><div className="eyebrow">Budgets</div></div>
            <Meter label="Spend" value={run.totals.cost_usd} max={b?.run_cost_budget_usd ?? 1} fmt={(n) => usd(n, 3)} />
            <Meter label="Tokens" value={run.totals.input_tokens + run.totals.output_tokens} max={b?.run_token_budget ?? 300000} fmt={compact} />
            <Meter label="Loop" value={run.iteration} max={b?.max_iterations ?? 3} fmt={(n) => String(n)} />
            <div className="grid grid-cols-2 gap-2 pt-1">
              <Mini icon={<ShieldCheck className="size-3.5" />} k="Guardrail hits" v={String(guardHits)} />
              <Mini icon={<Database className="size-3.5" />} k="Model calls" v={String(run.totals.calls)} />
            </div>
          </section>
        </aside>

        {/* ───────── center: graph + tabs ───────── */}
        <main className="min-w-0 space-y-5">
          <section className="surface overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3.5">
              <div className="flex items-center gap-3">
                <StatusChip status={run.status} />
                <span className="font-mono text-[12px] text-ink-400">{runId ?? "no run selected"}</span>
                {runId && <span className={cn("size-1.5 rounded-full", run.connected ? "bg-mint" : "bg-ink-100")} title={run.connected ? "live stream connected" : "stream idle"} />}
              </div>
              <div className="flex items-center gap-4 text-[12px] text-ink-400">
                <span>iteration <b className="tabular text-ink-700">{run.iteration}</b></span>
                {lastCritique && <span>critic <b className="tabular text-ink-700">{lastCritique.score.toFixed(2)}</b></span>}
                <span>spend <b className="tabular text-ink-700">{usd(run.totals.cost_usd, 3)}</b></span>
              </div>
            </div>
            <AgentGraph nodes={run.nodes} iteration={run.iteration} checks={checkCounts} />
          </section>

          <section className="surface p-5">
            <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
              <TabsList className="h-10 rounded-full bg-[#f3f4fa] p-1">
                {[["timeline", "Timeline", run.timeline.length], ["answer", "Answer", null], ["ledger", "Ledger", run.calls.length], ["trace", "Trace", run.spans.length], ["context", "Context", run.contexts.length]].map(([v, l, n]) => (
                  <TabsTrigger key={String(v)} value={String(v)} className="rounded-full px-4 text-[13px] data-active:bg-white data-active:shadow-sm">
                    {l}{n ? <span className="tabular ml-1.5 text-[11px] text-ink-400">{n}</span> : null}
                  </TabsTrigger>
                ))}
              </TabsList>
              <div className="mt-5 max-h-[68vh] min-h-[320px] overflow-y-auto pr-1">
                <TabsContent value="timeline"><Timeline items={run.timeline} /></TabsContent>
                <TabsContent value="answer"><ReportView text={run.report} streaming={run.nodes.synthesize === "active"} /></TabsContent>
                <TabsContent value="ledger"><Ledger runId={runId} calls={run.calls} totals={run.totals} /></TabsContent>
                <TabsContent value="trace"><TraceWaterfall spans={run.spans} /></TabsContent>
                <TabsContent value="context"><ContextPanel contexts={run.contexts} /></TabsContent>
              </div>
            </Tabs>
            {run.error && <p className="mt-4 rounded-lg bg-[#fff0f2] p-3 text-[12.5px] text-rose">{run.error}</p>}
          </section>
        </main>

        {/* ───────── right: review workspace ───────── */}
        <aside className="space-y-5">
          <section className={cn("surface p-5 transition-shadow", run.status === "needs_review" && "ring-2 ring-amber/50")}>
            <div className="flex items-center justify-between">
              <div className="eyebrow">Workspace</div>
              {run.status === "needs_review" && <span className="chip chip-amber animate-pulse">waiting for you</span>}
            </div>
            <h2 className="mt-2 text-[20px] font-light tracking-tight">Review, then <span className="font-accent">apply</span>.</h2>
            <div className="mt-4"><ReviewPanel runId={runId} proposals={run.proposals} applied={run.applied} status={run.status} /></div>
          </section>

          {lastCritique && (
            <section className="surface p-5">
              <div className="eyebrow">Critic</div>
              <div className="mt-3 flex items-end gap-2">
                <span className="tabular text-[44px] font-extralight leading-none">{lastCritique.score.toFixed(2)}</span>
                <span className={cn("chip mb-1.5", lastCritique.verdict === "pass" ? "chip-mint" : "chip-amber")}>{lastCritique.verdict}</span>
              </div>
              <p className="mt-2 text-[12.5px] text-ink-600">{run.critiques.length > 1 ? `Passed after ${run.critiques.length} iterations: the first pass missed ${run.critiques[0].gaps.join("; ").toLowerCase()}.` : "Weighted: grounding 40%, coverage 35%, actionability 25%."}</p>
            </section>
          )}

          <section className="surface p-5">
            <div className="flex items-center gap-2"><Ban className="size-4 text-rose" /><div className="eyebrow">Policies</div></div>
            <ul className="mt-3 space-y-2 text-[12.5px]">
              {[["forbid", "PII or external email in any message"], ["ask", "#exec-updates, tickets, any message"], ["allow", "read-only tools inside the loop"]].map(([d, t]) => (
                <li key={d} className="flex items-start gap-2">
                  <span className={cn("chip shrink-0", d === "forbid" ? "chip-rose" : d === "ask" ? "chip-amber" : "chip-ink")}>{d}</span><span className="text-ink-600">{t}</span>
                </li>
              ))}
            </ul>
          </section>

          {run.memory.some((m) => m.op === "write") && (
            <section className="surface p-5">
              <div className="eyebrow">Learned for next time</div>
              {run.memory.filter((m) => m.op === "write").flatMap((m) => m.items).map((m, i) => (
                <p key={i} className="mt-2 text-[12.5px] leading-relaxed text-ink-600"><span className="chip chip-iris mr-1.5">{m.kind}</span>{m.text}</p>
              ))}
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

function ModelCard({ role, m, tone }: { role: string; m?: { model: string; vendor: string; live: boolean }; tone: string }) {
  return (
    <div className="rounded-xl border border-border p-3">
      <div className="flex items-center gap-2"><span className={cn("size-4 rounded-full", tone)} /><span className="text-[11px] font-semibold tracking-[.12em] text-ink-400 uppercase">{role}</span></div>
      <div className="mt-1.5 truncate text-[13px] font-semibold" title={m?.model}>{m?.vendor ?? "…"}</div>
      <div className="truncate font-mono text-[10.5px] text-ink-400" title={m?.model}>{m?.model.split(":").at(-1) ?? ""}</div>
    </div>
  );
}

function Count({ n, label, cls }: { n: number; label: string; cls: string }) {
  return (
    <div className="rounded-xl bg-[#fafbff] py-2.5">
      <div className={cn("tabular text-[22px] font-light", cls)}>{n}</div>
      <div className="text-[10.5px] font-semibold tracking-[.12em] text-ink-400 uppercase">{label}</div>
    </div>
  );
}

function Mini({ icon, k, v }: { icon: React.ReactNode; k: string; v: string }) {
  return (
    <div className="rounded-xl border border-border p-2.5">
      <div className="flex items-center gap-1.5 text-[10.5px] font-semibold tracking-[.1em] text-ink-400 uppercase">{icon}{k}</div>
      <div className="tabular mt-1 text-[18px] font-light">{v}</div>
    </div>
  );
}
