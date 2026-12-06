"use client";

import { Check, FilePlus2, Loader2, X } from "lucide-react";
import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { AGENT_STYLE, Pill, compact, usd } from "@/components/site/brand";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api";
import type { ContextManifest, ModelCall, Proposal, Span, Totals } from "@/lib/types";
import { cn } from "@/lib/utils";

/* ───────────── Answer (streamed markdown with citation chips) ───────────── */
export function ReportView({ text, streaming }: { text: string; streaming: boolean }) {
  // Citations: "[a.md]", "[sql]" and grouped "[a.md, b.md]" all become source chips.
  const md = useMemo(() => text.replace(/\[((?:[\w.\-]+\.md|sql)(?:\s*[,;]\s*(?:[\w.\-]+\.md|sql))*)\]/g,
    (_, group: string) => group.split(/\s*[,;]\s*/).map((src) => "`§" + src + "`").join(" ")), [text]);
  if (!text) return <Empty>The synthesizer streams the final answer here once the critic is satisfied.</Empty>;
  return (
    <article className="max-w-none text-[14.5px] leading-relaxed text-ink-700">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: (p) => <h1 className="mb-3 text-[21px] font-semibold leading-snug tracking-[-.01em] text-ink-900" {...p} />,
          h2: (p) => <h2 className="mt-6 mb-2 text-[17px] font-semibold text-ink-900 first:mt-0" {...p} />,
          h3: (p) => <h3 className="mt-4 mb-1.5 text-[15px] font-semibold text-ink-900" {...p} />,
          table: (p) => (
            <div className="my-3 overflow-x-auto rounded-xl border border-border">
              <table className="w-full border-collapse text-[13.5px]" {...p} />
            </div>
          ),
          thead: (p) => <thead className="bg-[#f6f7fc] text-left text-[11px] font-semibold tracking-[.08em] text-ink-400 uppercase" {...p} />,
          th: (p) => <th className="px-3 py-2 font-semibold" {...p} />,
          td: (p) => <td className="tabular border-t border-border px-3 py-2" {...p} />,
          blockquote: (p) => <blockquote className="my-3 border-l-2 border-iris-300 pl-3 text-ink-600" {...p} />,
          ul: (p) => <ul className="my-2 space-y-1.5 pl-5 [list-style:disc] marker:text-iris-400" {...p} />,
          ol: (p) => <ol className="my-2 space-y-1.5 pl-5 [list-style:decimal] marker:text-iris-400" {...p} />,
          p: (p) => <p className="my-2" {...p} />,
          strong: (p) => <strong className="font-semibold text-ink-900" {...p} />,
          em: (p) => <em className="text-ink-600" {...p} />,
          code: ({ children }) => {
            const s = String(children);
            if (s.startsWith("§")) return <span className="chip chip-iris mx-0.5 h-5 px-1.5 align-middle normal-case tracking-normal">{s.slice(1)}</span>;
            return <code className="rounded bg-[#f3f4fa] px-1 py-0.5 font-mono text-[12px]">{children}</code>;
          },
        }}
      >
        {md}
      </ReactMarkdown>
      {streaming && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-iris-500 align-middle" />}
    </article>
  );
}

/* ───────────── Ledger: every model call, with the full conversation ───────────── */
export function Ledger({ runId, calls, totals }: { runId: string | null; calls: ModelCall[]; totals: Totals }) {
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof api.call>> | null>(null);
  const show = async (id: string) => {
    if (!runId) return;
    setOpen(id); setDetail(null);
    try { setDetail(await api.call(runId, id)); } catch (e) { toast.error(String(e)); }
  };
  if (!calls.length) return <Empty>Every model call (plan, step, check, critique, answer) lands here with tokens, cost and the full conversation.</Empty>;
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        {Object.entries(totals.by_vendor ?? {}).map(([v, c]) => <span key={v} className="chip chip-ink">{v} · {usd(c)}</span>)}
        <span className="chip chip-iris">{totals.calls} calls · {compact(totals.input_tokens + totals.output_tokens)} tokens</span>
      </div>
      <div className="overflow-hidden rounded-xl border border-border">
        <table className="w-full text-[12.5px]">
          <thead className="bg-[#fafbff] text-left text-[10.5px] font-semibold tracking-[.12em] text-ink-400 uppercase">
            <tr><th className="px-3 py-2">Agent</th><th className="px-3 py-2">Purpose</th><th className="px-3 py-2">Model</th><th className="px-3 py-2 text-right">Tokens</th><th className="px-3 py-2 text-right">Cost</th><th className="px-3 py-2 text-right">ms</th></tr>
          </thead>
          <tbody>
            {calls.map((c) => (
              <tr key={c.id} onClick={() => show(c.id)} className="cursor-pointer border-t border-border transition-colors hover:bg-iris-50/60">
                <td className="px-3 py-2"><span className={cn("chip", AGENT_STYLE[c.agent]?.chip ?? "chip-ink")}>{AGENT_STYLE[c.agent]?.label ?? c.agent}</span></td>
                <td className="px-3 py-2 font-mono text-[11.5px]">{c.purpose}</td>
                <td className="px-3 py-2 font-mono text-[11px] text-ink-600">{c.model}</td>
                <td className="tabular px-3 py-2 text-right">{compact(c.input_tokens)}/{compact(c.output_tokens)}</td>
                <td className="tabular px-3 py-2 text-right">{usd(c.cost_usd)}</td>
                <td className="tabular px-3 py-2 text-right text-ink-400">{c.latency_ms.toFixed(0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="max-h-[85vh] overflow-hidden sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>Model call · {detail?.purpose ?? "…"}</DialogTitle>
            <DialogDescription className="font-mono text-[11.5px]">
              {detail ? `${detail.model} · ${detail.input_tokens} in / ${detail.output_tokens} out · ${usd(detail.cost_usd, 5)} · ${detail.latency_ms} ms` : "loading"}
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[62vh] space-y-3 overflow-auto pr-1">
            {!detail && <Loader2 className="mx-auto size-5 animate-spin text-iris-500" />}
            {detail?.request.map((m, i) => (
              <div key={i} className={cn("rounded-xl border p-3", m.role === "system" ? "border-iris-100 bg-iris-50/50" : m.role === "ai" ? "border-border bg-white" : "border-border bg-[#fafbff]")}>
                <div className="mb-1 font-mono text-[10.5px] tracking-[.1em] text-ink-400 uppercase">{m.role}{m.name ? ` · ${m.name}` : ""}</div>
                <pre className="font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-ink-700">{m.content}</pre>
              </div>
            ))}
            {detail && (
              <div className="rounded-xl border border-mint/30 bg-[#effaf5] p-3">
                <div className="mb-1 font-mono text-[10.5px] tracking-[.1em] text-mint uppercase">response</div>
                <pre className="font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-ink-700">{detail.response || JSON.stringify(detail.tool_calls, null, 2)}</pre>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

/* ───────────── Trace waterfall (OpenTelemetry spans) ───────────── */
const KIND_COLOR: Record<string, string> = { node: "bg-iris-400", llm: "bg-sky-500", tool: "bg-mint", run: "bg-ink-600" };

export function TraceWaterfall({ spans }: { spans: Span[] }) {
  const rows = useMemo(() => {
    if (!spans.length) return [];
    const byId = new Map(spans.map((s) => [s.span_id, s]));
    const depth = (s: Span): number => { let d = 0; let p = s.parent_id; while (p && byId.has(p) && d < 6) { d++; p = byId.get(p)!.parent_id; } return d; };
    const t0 = Math.min(...spans.map((s) => s.start_ms));
    const t1 = Math.max(...spans.map((s) => s.end_ms));
    const total = Math.max(t1 - t0, 1);
    return [...spans].sort((a, b) => a.start_ms - b.start_ms).slice(0, 220).map((s) => ({
      s, d: depth(s), left: ((s.start_ms - t0) / total) * 100, width: Math.max(((s.end_ms - s.start_ms) / total) * 100, 0.4), ms: s.end_ms - s.start_ms,
    }));
  }, [spans]);
  if (!rows.length) return <Empty>OpenTelemetry spans for every node, model call and tool call appear here as a waterfall.</Empty>;
  return (
    <div>
      <div className="mb-3 flex gap-3 text-[11px] text-ink-400">{Object.entries(KIND_COLOR).slice(0, 3).map(([k, c]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={cn("size-2 rounded-sm", c)} />{k}</span>)}</div>
      <div className="space-y-[3px]">
        {rows.map(({ s, d, left, width, ms }) => (
          <div key={s.span_id} className="group grid grid-cols-[minmax(0,210px)_1fr_56px] items-center gap-3 text-[11.5px]">
            <span className="truncate font-mono text-ink-600" style={{ paddingLeft: d * 10 }} title={s.name}>{s.name}</span>
            <div className="relative h-3.5 rounded bg-[#f3f4fa]">
              <div className={cn("absolute top-0 h-full rounded transition-opacity group-hover:opacity-80", KIND_COLOR[s.kind] ?? "bg-ink-400", s.status === "ERROR" && "bg-rose")} style={{ left: `${left}%`, width: `${width}%` }} />
            </div>
            <span className="tabular text-right text-ink-400">{ms.toFixed(0)}ms</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ───────────── Context manifests (what each agent saw, and what was dropped) ───────────── */
export function ContextPanel({ contexts }: { contexts: { agent: string; task?: string; manifest: ContextManifest }[] }) {
  if (!contexts.length) return <Empty>Each agent&apos;s context window: which sections were included, compacted or dropped to stay inside the token budget.</Empty>;
  const palette = ["bg-iris-400", "bg-sky-500", "bg-mint", "bg-amber", "bg-rose", "bg-iris-200"];
  return (
    <div className="space-y-4">
      {contexts.map((c, i) => (
        <div key={i} className="rounded-xl border border-border p-3.5">
          <div className="flex items-center justify-between">
            <span className={cn("chip", AGENT_STYLE[c.agent]?.chip ?? "chip-ink")}>{AGENT_STYLE[c.agent]?.label ?? c.agent}{c.task ? ` · ${c.task}` : ""}</span>
            <span className="tabular text-[11.5px] text-ink-400">{c.manifest.used} / {c.manifest.budget} tokens</span>
          </div>
          <div className="mt-2.5 flex h-2.5 overflow-hidden rounded-full bg-ink-100">
            {c.manifest.included.map((s, j) => (
              <div key={s.name} className={palette[j % palette.length]} style={{ width: `${(s.tokens / c.manifest.budget) * 100}%` }} title={`${s.name}: ${s.tokens}`} />
            ))}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11.5px] text-ink-600">
            {c.manifest.included.map((s, j) => <span key={s.name} className="inline-flex items-center gap-1"><span className={cn("size-2 rounded-sm", palette[j % palette.length])} />{s.name} {s.tokens}{s.mode === "compacted" && <em className="text-amber"> (compacted from {s.original_tokens})</em>}</span>)}
            {c.manifest.dropped.map((s) => <span key={s.name} className="text-rose line-through">{s.name} {s.tokens}</span>)}
          </div>
        </div>
      ))}
    </div>
  );
}

/* ───────────── Review workspace: Apply / Discard ───────────── */
export function ReviewPanel({ runId, proposals, applied, status }: {
  runId: string | null; proposals: Proposal[]; applied: { id: string; status: string; result?: string }[]; status: string;
}) {
  const [decisions, setDecisions] = useState<Record<string, "apply" | "discard">>({});
  const [busy, setBusy] = useState(false);
  const doneMap = Object.fromEntries(applied.map((a) => [a.id, a]));
  const waiting = status === "needs_review";
  const submit = async () => {
    if (!runId) return;
    setBusy(true);
    try {
      const d = Object.fromEntries(proposals.map((p) => [p.id, decisions[p.id] ?? "discard"])) as Record<string, "apply" | "discard">;
      await api.review(runId, d);
      toast.success("Decision recorded. Resuming the run.");
    } catch (e) { toast.error(String(e)); } finally { setBusy(false); }
  };
  if (!proposals.length)
    return <p className="text-[13px] leading-relaxed text-ink-400">Side-effecting actions (tickets, messages) are staged here as a diff. Nothing happens until a person applies it. Unanswered requests are discarded after the Ask timeout.</p>;
  const nApply = proposals.filter((p) => decisions[p.id] === "apply").length;
  return (
    <div className="space-y-3">
      {proposals.map((p) => {
        const done = doneMap[p.id];
        const d = decisions[p.id];
        const args = p.args as Record<string, string>;
        return (
          <div key={p.id} className={cn("rounded-xl border p-3.5 transition-colors", d === "apply" && "border-mint/50 bg-[#f3fbf7]", d === "discard" && "opacity-60")}>
            <div className="flex items-center gap-2 font-mono text-[11px] text-mint"><FilePlus2 className="size-3.5" />+ {p.tool === "create_ticket" ? "tickets" : "outbox"}/{p.id}.json</div>
            <div className="mt-1.5 text-[14px] font-medium text-ink-900">{args.title ?? args.channel}</div>
            <p className="mt-1 line-clamp-3 text-[12.5px] text-ink-600">{args.body ?? args.message}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="chip chip-amber">ask · {p.policy.rule}</span>
              {args.priority && <span className="chip chip-ink">{args.priority}</span>}
              {args.owner_team && <span className="chip chip-sky">{args.owner_team}</span>}
            </div>
            <p className="mt-1.5 text-[11.5px] text-ink-400">{p.policy.reason}</p>
            {done ? (
              <div className={cn("mt-3 text-[12.5px] font-semibold", done.status === "applied" ? "text-mint" : "text-ink-400")}>{done.status === "applied" ? "✓ Applied" : "Discarded"}</div>
            ) : waiting && (
              <div className="mt-3 flex gap-2">
                <button onClick={() => setDecisions({ ...decisions, [p.id]: "discard" })} className={cn("inline-flex h-8 items-center gap-1 rounded-full border px-3 text-[12.5px] font-medium", d === "discard" ? "border-ink-900 bg-ink-900 text-white" : "border-border bg-white")}><X className="size-3.5" />Discard</button>
                <button onClick={() => setDecisions({ ...decisions, [p.id]: "apply" })} className={cn("inline-flex h-8 items-center gap-1 rounded-full border px-3 text-[12.5px] font-medium", d === "apply" ? "border-mint bg-mint text-white" : "border-border bg-white")}><Check className="size-3.5" />Apply</button>
              </div>
            )}
          </div>
        );
      })}
      {waiting && (
        <Pill variant="primary" onClick={submit} disabled={busy} className="w-full justify-between">
          {busy ? "Submitting…" : nApply ? `Apply ${nApply}, discard ${proposals.length - nApply}` : "Discard all"}
        </Pill>
      )}
    </div>
  );
}

/* ───────────── Meters ───────────── */
export function Meter({ label, value, max, fmt }: { label: string; value: number; max: number; fmt: (n: number) => string }) {
  const pct = Math.min(100, (value / Math.max(max, 1e-9)) * 100);
  return (
    <div>
      <div className="flex items-baseline justify-between text-[11.5px]"><span className="font-semibold tracking-[.1em] text-ink-400 uppercase">{label}</span><span className="tabular text-ink-700">{fmt(value)} <span className="text-ink-400">/ {fmt(max)}</span></span></div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-ink-100">
        <div className={cn("h-full rounded-full transition-[width] duration-500", pct > 85 ? "bg-rose" : pct > 60 ? "bg-amber" : "bg-iris-glow")} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="grid min-h-48 place-items-center px-6 text-center text-[13.5px] leading-relaxed text-ink-400">{children}</div>;
}
