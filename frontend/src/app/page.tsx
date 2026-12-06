import { Check, CircleDot, FileDiff, ShieldCheck, Sparkles } from "lucide-react";
import { Nav, Pill } from "@/components/site/brand";

const CONCEPTS = [
  ["01", "Harness engineering", "Every agent is a versioned spec: rules, tools, model, budgets and output contract, as data.", "app/harness/specs.py"],
  ["02", "Loop engineering", "Plan → act → critique → re-plan, bounded by iterations, steps, tokens and dollars.", "app/graph/builder.py"],
  ["03", "Context engineering", "Ranked sections in a token budget, compacted or dropped, with a manifest you can inspect.", "app/harness/context.py"],
  ["04", "Tool design", "Typed contracts with risk classes, timeouts and retries behind one guarded execution path.", "app/tools/registry.py"],
  ["05", "Memory architecture", "Checkpointed short-term state, a long-term store of lessons, and a BM25 knowledge base.", "app/memory/"],
  ["06", "Orchestration", "An orchestrator fans tasks out to parallel specialists, then a critic decides: pass or re-plan.", "app/graph/nodes.py"],
  ["07", "Guardrails & permissions", "Input, tool and output guards outside the model. RBAC. Allow / Ask / Forbid policies.", "app/security/"],
  ["08", "Evals for agents", "Golden missions graded on answers and behaviour, plus an LLM judge, as a CI gate.", "app/evals/"],
  ["09", "Human-in-the-loop", "Side effects are staged in a workspace. A person reviews the diff and applies or discards.", "nodes.py · review"],
  ["10", "Observability", "OpenTelemetry GenAI spans, a ledger of every model call, Prometheus metrics, JSON logs.", "app/observability/"],
];

const FLOW = [
  { k: "Guard", d: "injection · PII · policy" },
  { k: "Recall", d: "long-term memory" },
  { k: "Plan", d: "orchestrator" },
  { k: "Specialists", d: "parallel · tools", many: true },
  { k: "Check", d: "another vendor, every step" },
  { k: "Critique", d: "pass or re-plan" },
  { k: "Synthesize", d: "streamed · guarded" },
  { k: "Review", d: "apply / discard" },
];

export default function Home() {
  return (
    <main className="overflow-x-clip">
      {/* ───────────────── Hero ───────────────── */}
      <section className="bg-open-sky relative pb-28 pt-3">
        <Nav tone="dark" />
        <div className="mx-auto grid max-w-[1320px] gap-10 px-6 pt-16 lg:grid-cols-[1.15fr_1fr] lg:px-10 lg:pt-24">
          <div className="relative z-10">
            <span className="glass inline-flex h-8 items-center gap-2 rounded-full px-3.5 text-[11px] font-semibold tracking-[.16em] text-white/90">
              <span className="size-1.5 rounded-full bg-aqua shadow-[0_0_0_3px_rgba(92,200,247,.3)]" />
              CROSS-VENDOR AGENT RUNTIME · HARNESS 2026.12
            </span>
            <h1 className="animate-blur-rise mt-7 text-[clamp(34px,9vw,60px)] font-extralight leading-[.95] tracking-[-.035em] text-white lg:text-[clamp(56px,4.6vw,84px)]">
              <span className="block whitespace-nowrap">AGENTS DO WORK.</span>
              <span className="block whitespace-nowrap">OTHERS <span className="font-accent pr-2 text-[1.08em] tracking-normal">check</span> IT.</span>
            </h1>
            <p className="animate-blur-rise mt-7 max-w-[520px] text-[17px] leading-relaxed text-white/85 [animation-delay:120ms]">
              Specialist agents plan and act. A model from <em className="not-italic text-white">another vendor</em> checks every step.
              Every model call lands on a ledger with its cost. Nothing touches the real world until a person applies it.
            </p>
            <div className="animate-blur-rise mt-9 flex flex-wrap items-center gap-3 [animation-delay:220ms]">
              <Pill href="/cockpit" variant="brand">Run a mission</Pill>
              <Pill href="#architecture" variant="ghost-light" arrow={false}>How it works</Pill>
            </div>
            <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-white/75">
              <span className="inline-flex items-center gap-1.5"><CircleDot className="size-3.5" /> Claude does the work</span>
              <span className="inline-flex items-center gap-1.5"><ShieldCheck className="size-3.5" /> GPT checks each step</span>
              <span className="inline-flex items-center gap-1.5"><FileDiff className="size-3.5" /> you apply the diff</span>
            </div>
          </div>

          {/* sphere composition: worker ⟷ checker, and the person */}
          <div className="relative hidden min-h-[480px] lg:block" aria-hidden>
            <p className="absolute right-0 top-2 text-right text-[30px] font-light leading-tight text-white">
              Plan. Act. <span className="font-accent">Check.</span>
              <br />Apply. <span className="font-accent">Calmly.</span>
            </p>
            <div className="absolute left-[30%] top-[150px] h-[26px] w-[190px] origin-left rotate-[-32deg] rounded-full bg-gradient-to-r from-iris-400 to-iris-300 opacity-90" />
            <div className="bg-sphere animate-float absolute left-[34%] top-[70px] size-[230px] rounded-full shadow-[0_40px_80px_-30px_rgba(31,24,120,.7)]">
              <span className="absolute -left-24 top-20 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold tracking-[.14em] text-white backdrop-blur">WORKER · VENDOR A</span>
            </div>
            <div className="bg-sphere-aqua animate-float absolute left-[8%] top-[270px] size-[190px] rounded-full shadow-[0_40px_80px_-30px_rgba(20,60,160,.7)] [animation-delay:-2s]">
              <span className="absolute -bottom-9 left-6 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold tracking-[.14em] text-white backdrop-blur">CHECKER · VENDOR B</span>
            </div>
            <div className="bg-sphere animate-float absolute right-[4%] top-[300px] size-[150px] rounded-full opacity-95 [animation-delay:-4s]">
              <span className="absolute -bottom-9 right-2 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold tracking-[.14em] text-white backdrop-blur">YOU · APPLY</span>
            </div>
            <div className="absolute right-[30%] top-[190px] size-10 rounded-full bg-white/25 backdrop-blur-md" />
          </div>
        </div>

        {/* stats band */}
        <div className="relative z-10 mx-auto mt-16 max-w-[1240px] px-6">
          <div className="glass-light grid grid-cols-2 divide-ink-100 rounded-[1.6rem] px-2 py-7 md:grid-cols-4 md:divide-x">
            {[
              ["10 concepts", "AGENTIC PATTERNS, ONE RUNTIME"],
              ["2 vendors", "EVERY STEP CHECKED BY ANOTHER MODEL"],
              ["0", "SIDE EFFECTS WITHOUT A PERSON"],
              ["100%", "OF MODEL CALLS ON THE LEDGER"],
            ].map(([n, l]) => (
              <div key={n} className="px-6 py-2">
                <div className="text-[40px] font-light tracking-tight text-ink-900">{n}</div>
                <div className="mt-1 text-[11px] font-semibold tracking-[.14em] text-ink-600">{l}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ───────────────── Product windows ───────────────── */}
      <section className="mx-auto max-w-[1320px] px-6 py-24 lg:px-10">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="eyebrow">Product · calm where it matters</div>
            <h2 className="mt-3 text-[clamp(36px,4.6vw,60px)] font-light tracking-[-.03em]">One runtime, <span className="font-accent">every</span> check.</h2>
          </div>
          <p className="max-w-md text-[15px] text-ink-600">The cockpit shows the plan, each agent step, the other vendor&apos;s verdict, the cost of every call and the exact diff waiting for you.</p>
        </div>

        <div className="mt-12 grid gap-6 lg:grid-cols-[1fr_1.3fr_1fr]">
          <Window title="Mission · composer">
            <p className="text-[12px] text-ink-400">Operator · demo key</p>
            <p className="mt-1 text-[19px] font-medium leading-snug">Why did more customers cancel in October, and what should we do about it?</p>
            <div className="bg-iris-glow mt-5 rounded-2xl p-5 text-white">
              <div className="text-[11px] font-semibold tracking-[.16em] text-white/75">PLAN · ITERATION 1</div>
              {[["Researcher", "Root cause from postmortems"], ["Analyst", "Before/after latency, churn by segment"], ["Strategist", "Recommend + stage follow-ups"]].map(([a, t]) => (
                <div key={a} className="mt-3 flex items-start gap-2.5 text-[14px]"><span className="mt-1.5 size-1.5 rounded-full bg-white" /><span><b className="font-semibold">{a}</b> · {t}</span></div>
              ))}
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <Stat k="Budget" v="$1.00" s="hard stop per run" />
              <Stat k="Loop" v="≤ 3" s="iterations" />
            </div>
          </Window>

          <Window title="Live run · cross-vendor checks">
            <div className="flex items-center justify-between">
              <div><p className="text-[12px] text-ink-400">run_7f3a · analyst</p><p className="text-[15px] font-medium">sql_query · Europe load times: before / during / after the update</p></div>
              <span className="chip chip-mint"><span className="size-1.5 rounded-full bg-current" />Ledger synced</span>
            </div>
            <pre className="mt-4 overflow-hidden rounded-xl bg-[#f6f7fc] p-4 font-mono text-[12px] leading-relaxed text-ink-700">{`SELECT region,
  AVG(p95) FILTER (before)  →  208 ms
  AVG(p95) FILTER (during)  →  442 ms
  AVG(p95) FILTER (after)   →  210 ms`}</pre>
            <div className="mt-4 space-y-2.5">
              <Verdict tone="ok" who="gpt-5-mini · checker" text="Aggregated query, 3 rows; matches the objective." />
              <Verdict tone="concern" who="gpt-5-mini · checker" text="One passage comes from an untrusted source; don't cite it as fact." />
            </div>
            <div className="mt-4 grid grid-cols-3 gap-3">
              <Stat k="Calls" v="23" s="on the ledger" />
              <Stat k="Spend" v="$0.06" s="2 vendors" />
              <Stat k="Score" v="0.97" s="critic" />
            </div>
          </Window>

          <Window title="Workspace · review & apply">
            <p className="text-[12px] text-ink-400">Staged · nothing has happened yet</p>
            {[["tickets/t3.act_1.json", "P1 · Load-test residency at 3× peak", "ask-writes"], ["outbox/t3.act_2.json", "#exec-updates · churn summary", "ask-exec-channel"]].map(([p, t, r]) => (
              <div key={p} className="mt-3 rounded-xl border border-border p-3.5">
                <div className="font-mono text-[11.5px] text-mint">+ {p}</div>
                <div className="mt-1 text-[14px] font-medium">{t}</div>
                <div className="mt-1 text-[11.5px] text-ink-400">policy · {r}</div>
              </div>
            ))}
            <div className="mt-5 flex items-center gap-2">
              <span className="btn-pill btn-secondary h-10 text-[13px]">Discard</span>
              <span className="btn-pill btn-primary h-10 text-[13px]">Apply 2<span className="disc size-7"><Check className="size-3.5" /></span></span>
            </div>
          </Window>
        </div>
      </section>

      {/* ───────────────── Concepts ───────────────── */}
      <section id="concepts" className="bg-gradient-to-b from-sky-50 to-background py-24">
        <div className="mx-auto max-w-[1320px] px-6 lg:px-10">
          <div className="eyebrow">Built on the patterns that matter</div>
          <h2 className="mt-3 text-[clamp(36px,4.6vw,60px)] font-light tracking-[-.03em]">Ten concepts, <span className="font-accent">one</span> harness.</h2>
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {CONCEPTS.map(([n, t, d, w]) => (
              <article key={n} className="surface group p-5 transition-transform duration-300 hover:-translate-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[12px] text-iris-500">{n}</span>
                  <Sparkles className="size-4 text-iris-300 transition-colors group-hover:text-iris-500" />
                </div>
                <h3 className="mt-6 text-[17px] font-semibold leading-snug">{t}</h3>
                <p className="mt-2 text-[13.5px] leading-relaxed text-ink-600">{d}</p>
                <p className="mt-4 truncate font-mono text-[11px] text-ink-400">{w}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* ───────────────── Architecture ───────────────── */}
      <section id="architecture" className="mx-auto max-w-[1320px] px-6 py-24 lg:px-10">
        <div className="eyebrow">Architecture</div>
        <h2 className="mt-3 text-[clamp(36px,4.6vw,60px)] font-light tracking-[-.03em]">Clear sky, <span className="font-accent">calm</span> runs.</h2>
        <div className="surface mt-12 p-6 lg:p-10">
          <ol className="grid gap-3 md:grid-cols-4 lg:grid-cols-8">
            {FLOW.map((f, i) => (
              <li key={f.k} className="relative">
                <div className={`h-full rounded-2xl border p-4 ${f.k === "Check" ? "bg-sphere-aqua border-transparent text-white" : f.k === "Review" ? "bg-iris-glow border-transparent text-white" : "border-border bg-[#fafbff]"}`}>
                  <div className={`font-mono text-[11px] ${f.k === "Check" || f.k === "Review" ? "text-white/80" : "text-iris-500"}`}>{String(i + 1).padStart(2, "0")}</div>
                  <div className="mt-3 text-[16px] font-semibold">{f.k}{f.many && <span className="font-accent ml-1 text-[15px] font-normal">×3</span>}</div>
                  <div className={`mt-1 text-[12.5px] ${f.k === "Check" || f.k === "Review" ? "text-white/85" : "text-ink-600"}`}>{f.d}</div>
                </div>
              </li>
            ))}
          </ol>
          <div className="mt-8 grid gap-6 border-t border-border pt-8 md:grid-cols-3">
            <Spec t="Backend · Railway" items={["FastAPI · SSE event stream · OpenAPI", "LangGraph: Send fan-out, interrupt(), SQLite checkpoints", "OpenTelemetry → OTLP · Prometheus /metrics", "Postgres-ready (SQLAlchemy async)"]} />
            <Spec t="Frontend · Vercel" items={["Next.js 16 App Router · React 19", "Tailwind 4 · shadcn/ui (Base UI)", "React Flow live graph · Motion", "EventSource with Last-Event-ID resume"]} />
            <Spec t="Safety by construction" items={["Guards run outside the model", "Agents never exceed the caller's role", "Side effects staged; Ask times out to Discard", "Budgets enforced before money is spent"]} />
          </div>
        </div>
      </section>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-4 px-6 py-10 text-[13px] text-ink-400 lg:px-10">
          <span>Switchyard · a proof of concept by <b className="font-semibold text-ink-700">CreateAxis Solutions</b>. Demo data is fictional.</span>
          <span className="font-mono">LangGraph · FastAPI · Next.js · OpenTelemetry</span>
        </div>
      </footer>
    </main>
  );
}

function Window({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="surface overflow-hidden">
      <div className="window-dots border-b border-border bg-[#fafbff] px-4 py-3 text-[12px] text-ink-400">{title}</div>
      <div className="p-5">{children}</div>
    </div>
  );
}

function Stat({ k, v, s }: { k: string; v: string; s: string }) {
  return (
    <div className="rounded-xl border border-border p-3">
      <div className="text-[10.5px] font-semibold tracking-[.14em] text-ink-400 uppercase">{k}</div>
      <div className="tabular mt-1 text-[24px] font-light">{v}</div>
      <div className="text-[11.5px] text-ink-400">{s}</div>
    </div>
  );
}

function Verdict({ tone, who, text }: { tone: "ok" | "concern"; who: string; text: string }) {
  return (
    <div className={`flex gap-3 rounded-xl p-3 ${tone === "ok" ? "bg-[#effaf5]" : "bg-[#fff7e8]"}`}>
      <span className={`chip ${tone === "ok" ? "chip-mint" : "chip-amber"} shrink-0`}>{tone}</span>
      <div><div className="text-[13.5px]">{text}</div><div className="mt-0.5 font-mono text-[11px] text-ink-400">{who}</div></div>
    </div>
  );
}

function Spec({ t, items }: { t: string; items: string[] }) {
  return (
    <div>
      <div className="text-[13px] font-semibold">{t}</div>
      <ul className="mt-3 space-y-2">
        {items.map((i) => (
          <li key={i} className="flex gap-2 text-[13.5px] text-ink-600"><Check className="mt-0.5 size-4 shrink-0 text-iris-500" />{i}</li>
        ))}
      </ul>
    </div>
  );
}
