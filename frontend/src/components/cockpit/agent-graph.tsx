"use client";

import { Background, Handle, MarkerType, Position, ReactFlow, type BuiltInEdge, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Check, Loader2 } from "lucide-react";
import { useMemo } from "react";
import type { NodeState } from "@/hooks/use-run";
import { cn } from "@/lib/utils";

type Data = { label: string; sub: string; state: NodeState; tone: string; badge?: string };

const TONE: Record<string, string> = {
  ink: "bg-ink-900", sky: "bg-sky-500", mint: "bg-mint", amber: "bg-amber", rose: "bg-rose", iris: "bg-iris-500", aqua: "bg-aqua",
};

function AgentNode({ data }: NodeProps<Node<Data>>) {
  const { state } = data;
  return (
    <div
      className={cn(
        "relative w-[136px] rounded-2xl border bg-white px-3.5 py-2.5 shadow-[0_8px_22px_-16px_rgba(37,71,214,.5)] transition-all duration-300",
        state === "active" && "border-iris-400 ring-4 ring-iris-100 animate-pulse-ring",
        state === "done" && "border-[#bfe9d7]",
        state === "error" && "border-rose/60",
        state === "idle" && "border-border opacity-80",
      )}
    >
      <Handle type="target" position={Position.Left} className="!size-1.5 !border-0 !bg-ink-100" />
      <div className="flex items-center gap-2">
        <span className={cn("size-2 rounded-full", TONE[data.tone])} />
        <span className="text-[13px] font-semibold text-ink-900">{data.label}</span>
        <span className="ml-auto">
          {state === "active" && <Loader2 className="size-3.5 animate-spin text-iris-500" />}
          {state === "done" && <Check className="size-3.5 text-mint" strokeWidth={3} />}
        </span>
      </div>
      <div className="mt-0.5 text-[11px] text-ink-400">{data.sub}</div>
      {data.badge && <span className="absolute -right-2 -top-2 rounded-full bg-ink-900 px-1.5 py-0.5 text-[10px] font-semibold text-white">{data.badge}</span>}
      <Handle type="source" position={Position.Right} className="!size-1.5 !border-0 !bg-ink-100" />
      <Handle id="top" type="source" position={Position.Top} className="!opacity-0" />
      <Handle id="topin" type="target" position={Position.Top} className="!opacity-0" />
      <Handle id="bottom" type="source" position={Position.Bottom} className="!opacity-0" />
    </div>
  );
}

// Six columns; Guard/Recall and Review/Remember are stacked so the graph stays legible at card width.
const LAYOUT: { id: string; x: number; y: number; label: string; sub: string; tone: string }[] = [
  { id: "guard_input", x: 0, y: 50, label: "Guard", sub: "input guardrails", tone: "rose" },
  { id: "recall", x: 0, y: 250, label: "Recall", sub: "long-term memory", tone: "iris" },
  { id: "planner", x: 176, y: 150, label: "Planner", sub: "orchestrator", tone: "ink" },
  { id: "researcher", x: 352, y: 30, label: "Researcher", sub: "kb · fetch", tone: "sky" },
  { id: "analyst", x: 352, y: 150, label: "Analyst", sub: "sql · calculator", tone: "mint" },
  { id: "strategist", x: 352, y: 270, label: "Strategist", sub: "playbooks · actions", tone: "amber" },
  { id: "critic", x: 528, y: 150, label: "Critic", sub: "pass or re-plan", tone: "rose" },
  { id: "synthesize", x: 704, y: 150, label: "Synthesize", sub: "streamed answer", tone: "iris" },
  { id: "review", x: 880, y: 50, label: "Review", sub: "apply / discard", tone: "amber" },
  { id: "remember", x: 880, y: 250, label: "Remember", sub: "write lessons", tone: "iris" },
];

// [source, target, sourceHandle?, targetHandle?]
const EDGES: [string, string, string?, string?][] = [
  ["guard_input", "recall", "bottom", "topin"], ["recall", "planner"], ["planner", "researcher"], ["planner", "analyst"], ["planner", "strategist"],
  ["researcher", "critic"], ["analyst", "critic"], ["strategist", "critic"], ["critic", "synthesize"], ["synthesize", "review"],
  ["synthesize", "remember"], ["review", "remember", "bottom", "topin"],
];

export function AgentGraph({ nodes, iteration, checks }: { nodes: Record<string, NodeState>; iteration: number; checks: Record<string, number> }) {
  const rfNodes = useMemo<Node<Data>[]>(
    () => LAYOUT.map((n) => ({
      id: n.id, type: "agent", position: { x: n.x, y: n.y }, draggable: false, initialWidth: 136, initialHeight: 56,
      data: { label: n.label, sub: n.sub, tone: n.tone, state: nodes[n.id] ?? "idle",
        badge: checks[n.id] ? `${checks[n.id]}✓` : n.id === "planner" && iteration > 1 ? `×${iteration}` : undefined },
    })),
    [nodes, iteration, checks],
  );

  const rfEdges = useMemo<(Edge | BuiltInEdge)[]>(() => {
    const live = (id: string) => nodes[id] === "active";
    const base: (Edge | BuiltInEdge)[] = EDGES.map(([s, t, sh, th]) => ({
      id: `${s}-${t}`, source: s, target: t, sourceHandle: sh, targetHandle: th, type: sh ? "smoothstep" : undefined, animated: live(t),
      style: { stroke: nodes[t] && nodes[t] !== "idle" ? "#9886ff" : "#d6daea", strokeWidth: 1.6 },
      markerEnd: { type: MarkerType.ArrowClosed, color: nodes[t] && nodes[t] !== "idle" ? "#9886ff" : "#d6daea", width: 14, height: 14 },
    }));
    base.push({
      id: "loop", source: "critic", target: "planner", sourceHandle: "top", targetHandle: "topin", type: "smoothstep",
      pathOptions: { offset: 150, borderRadius: 18 }, // arc above the worker column instead of cutting through it
      animated: iteration > 1, label: iteration > 1 ? `re-plan · iteration ${iteration}` : "re-plan if gaps",
      labelStyle: { fontSize: 10, fill: "#7a819c" }, labelBgStyle: { fill: "#fbfbff" },
      style: { stroke: iteration > 1 ? "#ef4562" : "#c9cee0", strokeDasharray: "5 5", strokeWidth: 1.5 },
    });
    return base;
  }, [nodes, iteration]);

  return (
    <div className="h-[330px] w-full [&_.react-flow]:!bg-transparent">
      <ReactFlow
        nodes={rfNodes} edges={rfEdges} nodeTypes={{ agent: AgentNode }} forceColorMode="light" fitView fitViewOptions={{ padding: 0.06 }}
        proOptions={{ hideAttribution: true }} nodesConnectable={false} elementsSelectable={false} panOnScroll={false}
        zoomOnScroll={false} zoomOnPinch={false} panOnDrag={false} preventScrolling={false}
      >
        <Background gap={22} size={1} color="#e7e9f3" />
      </ReactFlow>
    </div>
  );
}
