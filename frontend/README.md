# Switchyard frontend

The Next.js 16 cockpit for the Switchyard runtime. See the [root README](../README.md) for the full picture.

| Route | |
|---|---|
| `/` | landing page: product, the ten concepts, architecture |
| `/cockpit` | start a mission and watch it live: the agent graph, timeline, streamed answer, model-call ledger, trace waterfall, context manifests, cross-vendor checks, budgets and the review workspace |
| `/cockpit?run=<id>` | replay any run from its persisted event log |
| `/runs` | run history |
| `/evals` | eval results; run the suite |

```bash
pnpm install
cp .env.example .env.local   # NEXT_PUBLIC_API_URL, NEXT_PUBLIC_DEMO_KEY
pnpm dev                     # http://localhost:3000
pnpm lint && pnpm build
```

The stack is React 19, Tailwind CSS 4, shadcn/ui on Base UI, React Flow, Motion, react-markdown and sonner. Live updates arrive over Server-Sent Events, through one `EventSource` per run, folded into a reducer in [`src/hooks/use-run.ts`](src/hooks/use-run.ts).

Design tokens (palette, type, pills, glass, spheres and motion) live in [`src/app/globals.css`](src/app/globals.css). The fonts are Hanken Grotesk, Instrument Serif and JetBrains Mono, loaded through `next/font`.
