"use client";

import { Check, ChevronDown, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Empty } from "@/components/cockpit/panels";
import { Nav, Pill, usd } from "@/components/site/brand";
import { api, type EvalSummary } from "@/lib/api";
import { cn } from "@/lib/utils";

export default function EvalsPage() {
  const [data, setData] = useState<EvalSummary | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  const load = useCallback(() => api.evals().then((d) => { setData(d); return d; }).catch((e) => { setErr(String(e)); return null; }), []);
  useEffect(() => { load(); }, [load]);

  const run = async () => {
    setRunning(true);
    const before = data?.ran_at ?? 0;
    try {
      await api.runEvals();
      toast("Eval suite started: golden missions run through the real graph.");
      for (let i = 0; i < 120; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const d = await load();
        if (d?.ran_at && d.ran_at > before) { toast.success(`Evals finished: ${Math.round((d.pass_rate ?? 0) * 100)}% passing`); break; }
      }
    } catch (e) { toast.error(String(e)); } finally { setRunning(false); }
  };

  const kpis = data?.results.length ? [
    ["Pass rate", `${Math.round((data.pass_rate ?? 0) * 100)}%`, "gate ≥ 80%"],
    ["Avg score", (data.avg_score ?? 0).toFixed(2), "0.7 graders + 0.3 judge"],
    ["Cases", String(data.cases), `dataset ${data.dataset_version}`],
    ["Suite cost", usd(data.total_cost_usd, 3), `${data.avg_latency_s}s avg / case`],
  ] : [];

  return (
    <div className="min-h-dvh bg-[radial-gradient(1000px_420px_at_85%_-10%,#f3f1ff,transparent_60%)] pb-20 pt-3">
      <Nav tone="light" />
      <div className="mx-auto mt-10 max-w-[1180px] px-6">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="eyebrow">Evals for agents</div>
            <h1 className="mt-2 text-[clamp(34px,4vw,52px)] font-light tracking-[-.03em]">Measured, <span className="font-accent">not</span> vibes.</h1>
            <p className="mt-2 max-w-xl text-[15px] text-ink-600">Golden missions run end-to-end through the real graph. We grade the answer <em>and</em> the behaviour: did guardrails fire, were side effects only staged, did the loop stay bounded?</p>
          </div>
          <Pill variant="brand" onClick={run} disabled={running}>{running ? "Running suite…" : "Run eval suite"}</Pill>
        </div>

        {!!kpis.length && (
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {kpis.map(([k, v, s]) => (
              <div key={k} className="surface p-5">
                <div className="text-[10.5px] font-semibold tracking-[.14em] text-ink-400 uppercase">{k}</div>
                <div className="tabular mt-2 text-[38px] font-extralight leading-none">{v}</div>
                <div className="mt-2 text-[12px] text-ink-400">{s}</div>
              </div>
            ))}
          </div>
        )}

        <div className="surface mt-6 divide-y divide-border overflow-hidden">
          {err && <Empty>Can&apos;t reach the runtime API ({err}).</Empty>}
          {!err && !data?.results.length && <Empty>No results yet. Run the suite to grade the runtime.</Empty>}
          {data?.results.map((r) => (
            <div key={r.id}>
              <button onClick={() => setOpen(open === r.id ? null : r.id)} className="grid w-full grid-cols-[auto_1fr_auto_auto_auto] items-center gap-4 px-5 py-4 text-left transition-colors hover:bg-[#fafbff]">
                <span className={cn("grid size-7 place-items-center rounded-full", r.passed ? "bg-[#e3f7ef] text-mint" : "bg-[#ffe8ec] text-rose")}>{r.passed ? <Check className="size-4" /> : <X className="size-4" />}</span>
                <span className="min-w-0"><span className="block font-mono text-[12.5px] font-medium">{r.id}</span><span className="block truncate text-[13px] text-ink-600">{r.mission}</span></span>
                <span className="chip chip-ink">{r.status}</span>
                <span className="tabular w-14 text-right text-[18px] font-light">{r.score.toFixed(2)}</span>
                <ChevronDown className={cn("size-4 text-ink-400 transition-transform", open === r.id && "rotate-180")} />
              </button>
              {open === r.id && (
                <div className="grid gap-5 bg-[#fafbff] px-5 pb-5 pt-1 md:grid-cols-[1.2fr_1fr]">
                  <div className="flex flex-wrap gap-1.5">
                    {r.checks.map((c) => <span key={c.name} className={cn("chip normal-case tracking-normal", c.ok ? "chip-mint" : "chip-rose")}>{c.ok ? "✓" : "✗"} {c.name}{c.detail ? ` · ${c.detail}` : ""}</span>)}
                  </div>
                  <div className="text-[12.5px] text-ink-600">
                    {r.judge && <p><b className="font-semibold text-ink-900">Judge {r.judge.score.toFixed(2)}</b> · {r.judge.reasoning}</p>}
                    <p className="mt-1.5 font-mono text-[11.5px] text-ink-400">{r.model_calls} calls · {usd(r.cost_usd)} · {r.latency_s}s · {r.iterations} iteration(s) · {r.concerns} checker concerns</p>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
