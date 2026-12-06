"use client";

import { Background, Handle, Position, ReactFlow, useNodesState, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useQuery } from "@tanstack/react-query";
import { Check, CircleAlert, Hand, Loader2, Mail, PenLine, Search, ShieldCheck, Sparkles, Target } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { API, DEMO, get, type GraphShape, type RunEvent } from "@/lib/api";
import { cn } from "@/components/ui";

const NODE_META: Record<string, { label: string; sub: string; icon: ReactNode; x: number; y: number }> = {
  gather_context: { label: "Gather context", sub: "Your facts + theirs, with ids", icon: <Search size={13} />, x: 0, y: 60 },
  pick_hooks: { label: "Pick hooks", sub: "Shared roots, company detail", icon: <Target size={13} />, x: 230, y: 60 },
  write: { label: "Write draft", sub: "Every sentence cites facts", icon: <PenLine size={13} />, x: 460, y: 60 },
  check: { label: "Truth check", sub: "Lint + numbers + judge model", icon: <ShieldCheck size={13} />, x: 460, y: 200 },
  finalize: { label: "Finalize", sub: "Signature, preflight score", icon: <Sparkles size={13} />, x: 690, y: 200 },
  review: { label: "Your review", sub: "Paused until you decide", icon: <Hand size={13} />, x: 690, y: 60 },
  send: { label: "Send", sub: "Guarded: only to your inbox", icon: <Mail size={13} />, x: 920, y: 60 },
};

export type NodeState = { status: "idle" | "running" | "done" | "error" | "waiting"; ms?: number; count: number; output?: unknown; error?: string | null };

function StepNode({ data }: NodeProps) {
  const d = data as unknown as { name: string; state: NodeState; selected: boolean };
  const meta = NODE_META[d.name];
  const s = d.state.status;
  return (
    <div className={cn("w-[200px] rounded-xl border bg-canvas px-3 py-2.5 shadow-xs transition-all duration-200",
      s === "running" && "border-accent animate-pulse-ring",
      s === "done" && "border-green-line",
      s === "error" && "border-red-line bg-red-bg/40",
      s === "waiting" && "border-purple-line bg-purple-bg/40",
      s === "idle" && "border-line opacity-70",
      d.selected && "ring-2 ring-accent-soft")}>
      <Handle type="target" position={Position.Left} className="!size-1.5 !bg-line !border-0" />
      <div className="flex items-center gap-2">
        <span className={cn("grid place-items-center size-6 rounded-md border",
          s === "done" ? "bg-green-bg text-green border-green-line" : s === "running" ? "bg-accent-soft text-[#9a5800] border-accent-line" :
            s === "error" ? "bg-red-bg text-red border-red-line" : s === "waiting" ? "bg-purple-bg text-purple border-purple-line" : "bg-surface text-ink-3 border-line")}>
          {s === "running" ? <Loader2 size={13} className="animate-spin" /> : s === "done" ? <Check size={13} /> : s === "error" ? <CircleAlert size={13} /> : meta?.icon}
        </span>
        <span className="text-[13px] font-medium">{meta?.label ?? d.name}</span>
        {d.state.count > 1 && <span className="ml-auto text-[11px] text-[#9a5800] font-medium">×{d.state.count}</span>}
      </div>
      <div className="mt-1 text-[11.5px] text-ink-4 flex justify-between gap-2">
        <span className="truncate">{s === "waiting" ? "Waiting for you" : meta?.sub}</span>
        {d.state.ms !== undefined && <span className="tabular-nums shrink-0">{(d.state.ms / 1000).toFixed(1)}s</span>}
      </div>
      <Handle type="source" position={Position.Right} className="!size-1.5 !bg-line !border-0" />
    </div>
  );
}

const nodeTypes = { step: StepNode };

export function reduceEvents(events: RunEvent[]): Record<string, NodeState> {
  const st: Record<string, NodeState> = {};
  for (const e of events) {
    if (!e.node) {
      if (e.type === "interrupt") for (const n of e.waiting_on ?? []) st[n] = { ...(st[n] ?? { count: 0 }), status: "waiting" };
      continue;
    }
    const prev = st[e.node] ?? { status: "idle", count: 0 };
    if (e.type === "node_start") st[e.node] = { ...prev, status: "running", count: prev.count + 1 };
    if (e.type === "node_end") st[e.node] = { ...prev, status: e.status === "error" ? "error" : e.status === "interrupt" ? "waiting" : "done", ms: e.ms, output: e.output, error: e.error };
  }
  return st;
}

export function useRunEvents(runId: number | null, replay = DEMO) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  useEffect(() => {
    setEvents([]);
    if (runId === null) return;
    if (replay) {
      let cancelled = false;
      get<{ events: RunEvent[] }>(`/runs/${runId}`).then(async (r) => {
        for (const e of r.events) {
          if (cancelled) return;
          setEvents((prev) => [...prev, e]);
          await new Promise((res) => setTimeout(res, e.type === "node_start" ? 380 : 140));
        }
      });
      return () => { cancelled = true; };
    }
    const es = new EventSource(`${API}/runs/${runId}/stream`);
    es.addEventListener("run", (msg) => setEvents((prev) => [...prev, JSON.parse((msg as MessageEvent).data)]));
    es.onerror = () => es.close();
    return () => es.close();
  }, [runId, replay]);
  return events;
}

export function RunCanvas({ events, height = 300, onSelect, selected }: {
  events: RunEvent[]; height?: number; onSelect?: (node: string) => void; selected?: string | null;
}) {
  const shape = useQuery({ queryKey: ["graph-shape"], queryFn: () => get<GraphShape>("/graph/shape"), staleTime: Infinity });
  const states = useMemo(() => reduceEvents(events), [events]);
  const nodes: Node[] = useMemo(() => (shape.data?.nodes ?? Object.keys(NODE_META)).map((name) => ({
    id: name, type: "step", position: { x: NODE_META[name]?.x ?? 0, y: NODE_META[name]?.y ?? 0 },
    data: { name, state: states[name] ?? { status: "idle", count: 0 }, selected: selected === name },
    draggable: false,
  })), [shape.data, states, selected]);
  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<Node>(nodes);
  useEffect(() => {
    setRfNodes((prev) => nodes.map((n) => {
      const old = prev.find((p) => p.id === n.id);
      return old ? { ...old, position: n.position, data: n.data } : n;
    }));
  }, [nodes]);
  const edges: Edge[] = useMemo(() => (shape.data?.edges ?? []).map(([a, b]) => {
    const live = states[a]?.status === "done" && (states[b]?.status && states[b].status !== "idle");
    const loop = (a === "check" && b === "write") || (a === "review" && b === "pick_hooks");
    return {
      id: `${a}-${b}`, source: a, target: b, type: "smoothstep", animated: states[b]?.status === "running",
      style: { stroke: live ? "#10b981" : loop ? "#d6c6fb" : "#d4d8de", strokeWidth: live ? 1.6 : 1.2, strokeDasharray: loop ? "4 4" : undefined },
      label: a === "check" && b === "write" ? "revise" : a === "review" && b === "pick_hooks" ? "regenerate" : undefined,
      labelStyle: { fontSize: 10.5, fill: "#8f99a8" }, labelBgStyle: { fill: "#fafafb" },
    };
  }), [shape.data, states]);

  return (
    <div className="rounded-xl border border-line overflow-hidden" style={{ height }}>
      <ReactFlow nodes={rfNodes} onNodesChange={onNodesChange} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.12 }}
        proOptions={{ hideAttribution: true }} nodesConnectable={false} elementsSelectable={!!onSelect}
        onNodeClick={(_, n) => onSelect?.(n.id)} panOnScroll zoomOnScroll={false} minZoom={0.4}>
        <Background color="#d9dde3" gap={16} size={1} />
      </ReactFlow>
    </div>
  );
}

export function RunLog({ events }: { events: RunEvent[] }) {
  return (
    <div className="rounded-xl bg-[#17181b] text-[#d7dae0] shadow-[var(--shadow-pop)] overflow-hidden">
      <div className="flex items-center gap-1.5 px-3 h-8 border-b border-white/5">
        <span className="size-2.5 rounded-full bg-[#ff5f57]" /><span className="size-2.5 rounded-full bg-[#febc2e]" /><span className="size-2.5 rounded-full bg-[#28c840]" />
        <span className="ml-2 text-[11.5px] text-white/40 font-mono">overlap · agent log</span>
      </div>
      <div className="max-h-[220px] overflow-y-auto scrollbar-thin px-3 py-2 font-mono text-[11.5px] leading-[18px] space-y-0.5">
        {!events.length && <div className="text-white/40">waiting for events…</div>}
        {events.map((e, i) => (
          <div key={i} className="flex gap-2">
            <span className={cn(e.type === "run_error" || e.status === "error" ? "text-[#ff7b72]" : e.type === "interrupt" ? "text-[#d2a8ff]" : e.type === "node_end" ? "text-[#7ee787]" : "text-[#f0b72f]")}>●</span>
            <span className="text-white/80">
              {e.type === "run_start" && `run started (${e.label})`}
              {e.type === "node_start" && `${e.node} …`}
              {e.type === "node_end" && `${e.node} ${e.status}${e.ms !== undefined ? ` · ${(e.ms / 1000).toFixed(1)}s` : ""}`}
              {e.type === "interrupt" && "paused for your review"}
              {e.type === "run_end" && "run complete"}
              {e.type === "run_error" && `failed: ${e.error}`}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
