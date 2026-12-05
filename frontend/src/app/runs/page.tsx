"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Nav, StatusChip, usd } from "@/components/site/brand";
import { Empty } from "@/components/cockpit/panels";
import { api } from "@/lib/api";
import type { RunSummary } from "@/lib/types";

export default function RunsPage() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const load = () => api.runs().then(setRuns).catch((e) => setErr(String(e)));
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="min-h-dvh bg-[radial-gradient(1000px_420px_at_85%_-10%,#e4ecfd,transparent_60%)] pb-20 pt-3">
      <Nav tone="light" />
      <div className="mx-auto mt-10 max-w-[1180px] px-6">
        <div className="eyebrow">History</div>
        <h1 className="mt-2 text-[clamp(34px,4vw,52px)] font-light tracking-[-.03em]">Every run, <span className="font-accent">replayable</span>.</h1>
        <p className="mt-2 max-w-xl text-[15px] text-ink-600">Events are persisted, so opening a run replays its full timeline, checks and ledger, even after the backend restarts.</p>
        <div className="surface mt-8 overflow-hidden">
          {err && <Empty>Can&apos;t reach the runtime API ({err}).</Empty>}
          {!err && runs?.length === 0 && <Empty>No runs yet. Start one from the cockpit.</Empty>}
          {!!runs?.length && (
            <table className="w-full text-[13.5px]">
              <thead className="bg-[#fafbff] text-left text-[10.5px] font-semibold tracking-[.12em] text-ink-400 uppercase">
                <tr><th className="px-5 py-3">Mission</th><th className="px-3 py-3">Status</th><th className="px-3 py-3 text-right">Critic</th><th className="px-3 py-3 text-right">Calls</th><th className="px-3 py-3 text-right">Concerns</th><th className="px-3 py-3 text-right">Spend</th><th className="px-5 py-3 text-right">When</th></tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} className="border-t border-border transition-colors hover:bg-iris-50/50">
                    <td className="max-w-[420px] px-5 py-3"><Link href={`/cockpit?run=${r.id}`} className="block truncate font-medium hover:text-iris-600">{r.mission}</Link><span className="font-mono text-[11px] text-ink-400">{r.id}</span></td>
                    <td className="px-3 py-3"><StatusChip status={r.status} /></td>
                    <td className="tabular px-3 py-3 text-right">{r.summary.score?.toFixed(2) ?? "–"}</td>
                    <td className="tabular px-3 py-3 text-right">{r.summary.calls ?? "–"}</td>
                    <td className="tabular px-3 py-3 text-right">{r.summary.concerns ?? "–"}</td>
                    <td className="tabular px-3 py-3 text-right">{r.summary.cost_usd != null ? usd(r.summary.cost_usd, 3) : "–"}</td>
                    <td className="px-5 py-3 text-right text-[12px] text-ink-400">{new Date(r.created_at * 1000).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
