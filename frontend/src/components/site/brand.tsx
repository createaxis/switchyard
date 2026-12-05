import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

export function Logo({ light = false, className }: { light?: boolean; className?: string }) {
  return (
    <Link href="/" className={cn("group flex items-center gap-2.5", className)} aria-label="Switchyard home">
      <span className="relative block h-7 w-8" aria-hidden>
        <span className="bg-sphere absolute left-0 top-1.5 size-[18px] rounded-full shadow-[0_4px_10px_-3px_rgba(69,55,184,.6)] transition-transform duration-300 group-hover:-translate-y-0.5" />
        <span className="bg-sphere-aqua absolute right-0 top-0 size-[14px] rounded-full transition-transform duration-300 group-hover:translate-y-0.5" />
        <span className="absolute bottom-0 right-1 size-[10px] rounded-full bg-iris-300" />
      </span>
      <span className={cn("text-[17px] font-semibold tracking-[.14em]", light ? "text-white" : "text-ink-900")}>SWITCHYARD</span>
    </Link>
  );
}

type PillProps = { children: React.ReactNode; variant?: "primary" | "brand" | "secondary" | "ghost-light"; href?: string; className?: string; arrow?: boolean } &
  Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "className">;

export function Pill({ children, variant = "primary", href, className, arrow = true, ...rest }: PillProps) {
  const cls = cn("btn-pill", `btn-${variant}`, !arrow && "pr-5", "disabled:opacity-60 disabled:pointer-events-none", className);
  const inner = (
    <>
      <span>{children}</span>
      {arrow && (variant === "primary" || variant === "brand") && (
        <span className="disc"><ArrowRight className="size-4" strokeWidth={2.2} /></span>
      )}
    </>
  );
  if (href) return <Link href={href} className={cls}>{inner}</Link>;
  return <button className={cls} {...rest}>{inner}</button>;
}

const NAV = [
  { href: "/cockpit", label: "Cockpit" },
  { href: "/runs", label: "Runs" },
  { href: "/evals", label: "Evals" },
  { href: "/#concepts", label: "Concepts" },
  { href: "/#architecture", label: "Architecture" },
];

export function Nav({ tone = "dark", right }: { tone?: "dark" | "light"; right?: React.ReactNode }) {
  const dark = tone === "dark";
  return (
    <header className="sticky top-3 z-40 mx-auto w-full max-w-[1320px] px-4 sm:px-6">
      <nav className={cn("flex h-14 items-center justify-between rounded-full pl-5 pr-2", dark ? "glass" : "glass-light shadow-[0_10px_30px_-20px_rgba(37,71,214,.35)]")}>
        <Logo light={dark} />
        <ul className="hidden items-center gap-7 md:flex">
          {NAV.map((n) => (
            <li key={n.href}>
              <Link href={n.href} className={cn("text-[14px] font-medium transition-opacity hover:opacity-100", dark ? "text-white/85" : "text-ink-600 opacity-90")}>
                {n.label}
              </Link>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-2">
          {right}
          <Pill href="/cockpit" variant="primary" className="h-10 text-[13px]">Open cockpit</Pill>
        </div>
      </nav>
    </header>
  );
}

const STATUS: Record<string, { cls: string; label: string }> = {
  idle: { cls: "chip-ink", label: "Idle" }, queued: { cls: "chip-ink", label: "Queued" }, running: { cls: "chip-iris", label: "Running" },
  needs_review: { cls: "chip-amber", label: "Needs review" }, done: { cls: "chip-mint", label: "Done" }, blocked: { cls: "chip-rose", label: "Blocked" },
  failed: { cls: "chip-rose", label: "Failed" }, cancelled: { cls: "chip-ink", label: "Cancelled" },
};

export function StatusChip({ status }: { status: string }) {
  const s = STATUS[status] ?? STATUS.idle;
  return (
    <span className={cn("chip", s.cls)}>
      <span className={cn("size-1.5 rounded-full bg-current", status === "running" && "animate-pulse")} />
      {s.label}
    </span>
  );
}

export const AGENT_STYLE: Record<string, { dot: string; chip: string; label: string }> = {
  planner: { dot: "bg-ink-900", chip: "chip-ink", label: "Planner" },
  researcher: { dot: "bg-sky-500", chip: "chip-sky", label: "Researcher" },
  analyst: { dot: "bg-mint", chip: "chip-mint", label: "Analyst" },
  strategist: { dot: "bg-amber", chip: "chip-amber", label: "Strategist" },
  critic: { dot: "bg-rose", chip: "chip-rose", label: "Critic" },
  checker: { dot: "bg-aqua", chip: "chip-sky", label: "Checker" },
  synthesizer: { dot: "bg-iris-500", chip: "chip-iris", label: "Synthesizer" },
  judge: { dot: "bg-iris-300", chip: "chip-iris", label: "Judge" },
};

export function usd(n: number | undefined, digits = 4) {
  return `$${(n ?? 0).toFixed(digits)}`;
}
export function compact(n: number | undefined) {
  const v = n ?? 0;
  return v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v);
}
