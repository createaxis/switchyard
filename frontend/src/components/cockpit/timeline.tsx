"use client";

import { AnimatePresence, motion } from "motion/react";
import { Brain, Database, Gavel, GitBranch, Hand, RotateCcw, Shield, ShieldAlert, Sparkles, Wrench } from "lucide-react";
import { useState } from "react";
import { AGENT_STYLE } from "@/components/site/brand";
import type { TimelineItem } from "@/hooks/use-run";
import type { GuardFinding, PlanTask } from "@/lib/types";
import { cn } from "@/lib/utils";

const Row = ({ icon, children, tone = "default" }: { icon: React.ReactNode; children: React.ReactNode; tone?: "default" | "warn" | "bad" | "good" }) => (
  <motion.li
    layout initial={{ opacity: 0, y: 8, filter: "blur(4px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
    transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
    className="relative flex gap-3 pl-1"
  >
    <span className={cn("relative z-10 mt-0.5 grid size-7 shrink-0 place-items-center rounded-full border bg-white",
      tone === "warn" && "border-amber/40 text-amber", tone === "bad" && "border-rose/40 text-rose",
      tone === "good" && "border-mint/40 text-mint", tone === "default" && "border-border text-ink-600")}>{icon}</span>
    <div className="min-w-0 flex-1 pb-4">{children}</div>
  </motion.li>
);

const AgentTag = ({ agent }: { agent?: string }) => {
  const s = AGENT_STYLE[agent ?? ""] ?? AGENT_STYLE.planner;
  return <span className={cn("chip", s.chip)}>{s.label}</span>;
};

function Output({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  if (!text) return null;
  return (
    <div className="mt-1.5">
      <button onClick={() => setOpen(!open)} className="text-[11.5px] font-medium text-iris-600 hover:underline">{open ? "Hide output" : "Show output"}</button>
      {open && <pre className="mt-1.5 max-h-56 overflow-auto rounded-lg bg-[#f6f7fc] p-3 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-ink-700">{text}</pre>}
    </div>
  );
}

export function Timeline({ items }: { items: TimelineItem[] }) {
  if (!items.length)
    return <div className="grid h-60 place-items-center text-[14px] text-ink-400">Events stream here as agents plan, act and get checked.</div>;
  return (
    <ol className="relative before:absolute before:left-[17px] before:top-2 before:bottom-2 before:w-px before:bg-border">
      <AnimatePresence initial={false}>
        {items.map((it) => {
          const d = it.data as Record<string, unknown>;
          switch (it.kind) {
            case "plan": {
              const plan = d.plan as { rationale: string; iteration: number; tasks: PlanTask[] };
              return (
                <Row key={it.id} icon={<GitBranch className="size-3.5" />}>
                  <div className="flex items-center gap-2"><AgentTag agent="planner" /><span className="text-[13px] font-semibold">Plan · iteration {plan.iteration}</span></div>
                  <p className="mt-1 text-[13px] text-ink-600">{plan.rationale}</p>
                  <div className="mt-2 grid gap-1.5">
                    {plan.tasks.map((t) => (
                      <div key={t.id} className="flex items-start gap-2 rounded-lg border border-border bg-[#fafbff] px-2.5 py-1.5 text-[12.5px]">
                        <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", AGENT_STYLE[t.agent]?.dot)} />
                        <span><b className="font-semibold">{AGENT_STYLE[t.agent]?.label}</b> · {t.objective}</span>
                      </div>
                    ))}
                  </div>
                </Row>
              );
            }
            case "step": {
              const calls = (d.tool_calls as { name: string }[]) ?? [];
              return (
                <Row key={it.id} icon={<Brain className="size-3.5" />}>
                  <div className="flex flex-wrap items-center gap-2"><AgentTag agent={it.agent} /><span className="text-[12px] text-ink-400">step {Number(d.step) + 1}</span>
                    {d.final ? <span className="chip chip-mint">final</span> : calls.map((c, i) => <span key={i} className="font-mono text-[11.5px] text-ink-600">→ {c.name}</span>)}</div>
                  {d.thought ? <p className="mt-1 text-[13px] text-ink-700">{String(d.thought)}</p> : null}
                </Row>
              );
            }
            case "tool": {
              const policy = d.policy as { decision: string; rule: string } | undefined;
              const ok = Boolean(d.ok);
              return (
                <Row key={it.id} icon={<Wrench className="size-3.5" />} tone={!ok ? "bad" : d.proposed ? "warn" : "default"}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[12.5px] font-medium">{String(d.tool)}</span>
                    {policy && <span className={cn("chip", policy.decision === "allow" ? "chip-ink" : policy.decision === "ask" ? "chip-amber" : "chip-rose")}>{policy.decision} · {policy.rule}</span>}
                    {!ok && <span className="chip chip-rose">error</span>}
                    <span className="tabular ml-auto text-[11px] text-ink-400">{Number(d.latency_ms).toFixed(0)} ms</span>
                  </div>
                  <code className="mt-1 block truncate font-mono text-[11px] text-ink-400">{JSON.stringify(d.args)}</code>
                  {((d.findings as GuardFinding[]) ?? []).map((f, i) => <p key={i} className="mt-1 text-[12px] text-amber">⚠ {f.detail}</p>)}
                  <Output text={String(d.output ?? "")} />
                </Row>
              );
            }
            case "check": {
              const v = String(d.verdict);
              return (
                <Row key={it.id} icon={<Shield className="size-3.5" />} tone={v === "ok" ? "good" : v === "concern" ? "warn" : "bad"}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={cn("chip", v === "ok" ? "chip-mint" : v === "concern" ? "chip-amber" : "chip-rose")}>{v}</span>
                    <span className="text-[12px] text-ink-400">cross-vendor check of <span className="font-mono">{String(d.tool)}</span></span>
                  </div>
                  <p className="mt-1 text-[13px] text-ink-700">{String(d.note)}</p>
                  <p className="mt-0.5 font-mono text-[10.5px] text-ink-400">{String(d.worker)} → checked by {String(d.checker)}</p>
                </Row>
              );
            }
            case "finding":
              return (
                <Row key={it.id} icon={<Sparkles className="size-3.5" />} tone="good">
                  <div className="flex items-center gap-2"><AgentTag agent={it.agent} /><span className="text-[13px] font-semibold">Findings</span><span className="text-[11.5px] text-ink-400">{String(d.steps)} tool calls</span></div>
                  <pre className="mt-1.5 font-sans text-[12.5px] leading-relaxed whitespace-pre-wrap text-ink-700">{String(d.summary)}</pre>
                </Row>
              );
            case "critique": {
              const pass = d.verdict === "pass";
              return (
                <Row key={it.id} icon={<Gavel className="size-3.5" />} tone={pass ? "good" : "warn"}>
                  <div className="flex items-center gap-2"><AgentTag agent="critic" /><span className={cn("chip", pass ? "chip-mint" : "chip-amber")}>{String(d.verdict)}</span>
                    <span className="tabular text-[13px] font-semibold">score {Number(d.score).toFixed(2)}</span></div>
                  <div className="mt-2 grid grid-cols-3 gap-2">
                    {(["grounding", "coverage", "actionability"] as const).map((k) => (
                      <div key={k}>
                        <div className="flex justify-between text-[10.5px] text-ink-400"><span>{k}</span><span className="tabular">{Number(d[k]).toFixed(2)}</span></div>
                        <div className="mt-1 h-1.5 rounded-full bg-ink-100"><div className="h-full rounded-full bg-iris-500" style={{ width: `${Number(d[k]) * 100}%` }} /></div>
                      </div>
                    ))}
                  </div>
                  {((d.gaps as string[]) ?? []).map((g) => <p key={g} className="mt-1.5 text-[12.5px] text-amber">Gap: {g}</p>)}
                </Row>
              );
            }
            case "loop":
              return (
                <Row key={it.id} icon={<RotateCcw className="size-3.5" />} tone="warn">
                  <p className="text-[13px] font-semibold">Loop → iteration {String(d.iteration)}</p>
                  <p className="text-[12.5px] text-ink-600">Re-planning to close: {((d.reason as string[]) ?? []).join("; ")}</p>
                </Row>
              );
            case "guard": {
              const fs = (d.findings as GuardFinding[]) ?? [];
              const blocked = !d.allowed;
              return (
                <Row key={it.id} icon={<ShieldAlert className="size-3.5" />} tone={blocked ? "bad" : "warn"}>
                  <p className="text-[13px] font-semibold">Guardrails · {String(d.stage)} {blocked ? "blocked" : "intervened"}</p>
                  {fs.map((f, i) => <p key={i} className="text-[12.5px] text-ink-600"><span className="font-mono text-[11px] text-ink-400">{f.rule}</span> · {f.detail}</p>)}
                </Row>
              );
            }
            case "memory": {
              const items = (d.items as { text: string; kind?: string }[]) ?? [];
              return (
                <Row key={it.id} icon={<Database className="size-3.5" />}>
                  <p className="text-[13px] font-semibold">Memory · {d.op === "recall" ? `recalled ${items.length}` : `saved ${items.length}`}</p>
                  {items.slice(0, 2).map((m, i) => <p key={i} className="truncate text-[12.5px] text-ink-600">{m.kind ? `${m.kind}: ` : ""}{m.text}</p>)}
                </Row>
              );
            }
            case "review":
              return (
                <Row key={it.id} icon={<Hand className="size-3.5" />} tone="warn">
                  <p className="text-[13px] font-semibold">Paused for a person · {((d.proposals as unknown[]) ?? []).length} staged changes</p>
                  <p className="text-[12.5px] text-ink-600">Review the workspace on the right, then apply or discard.</p>
                </Row>
              );
            case "applied":
              return (
                <Row key={it.id} icon={<Hand className="size-3.5" />} tone="good">
                  <p className="text-[13px] font-semibold">Review complete · by {String(d.by)}</p>
                  {((d.items as { id: string; tool: string; status: string }[]) ?? []).map((a) => (
                    <p key={a.id} className="text-[12.5px] text-ink-600"><span className="font-mono">{a.id}</span> {a.tool} → <b className={a.status === "applied" ? "text-mint" : "text-ink-400"}>{a.status}</b></p>
                  ))}
                </Row>
              );
            default:
              return (
                <Row key={it.id} icon={<Sparkles className="size-3.5" />}><p className="text-[12.5px] text-ink-600">{String(d.text ?? it.kind)}</p></Row>
              );
          }
        })}
      </AnimatePresence>
    </ol>
  );
}
