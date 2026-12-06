"use client";

import { useQuery } from "@tanstack/react-query";
import { Bot, CircleAlert, CircleCheck, Hand, Loader2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { RunCanvas, RunLog, reduceEvents, useRunEvents } from "@/components/runs/canvas";
import { Page } from "@/components/shell/page";
import { Card, Chip, Empty, SectionTitle, Skeleton, Stat, cn } from "@/components/ui";
import { get, type RunSummary } from "@/lib/api";

const ICON: Record<string, React.ReactNode> = {
  running: <Loader2 size={13} className="animate-spin text-accent" />, done: <CircleCheck size={13} className="text-green" />,
  failed: <CircleAlert size={13} className="text-red" />, waiting: <Hand size={13} className="text-purple" />,
};

function RunsInner() {
  const params = useSearchParams();
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => get<RunSummary[]>("/runs?limit=80"), refetchInterval: 4000 });
  const [openId, setOpenId] = useState<number | null>(null);
  const [node, setNode] = useState<string | null>(null);
  useEffect(() => {
    const id = params.get("open");
    if (id) setOpenId(Number(id));
    else if (!openId && runs.data?.length) setOpenId(runs.data[0].id);
  }, [params, runs.data, openId]);
  const events = useRunEvents(openId);
  const states = useMemo(() => reduceEvents(events), [events]);
  const list = runs.data ?? [];
  const stats = useMemo(() => {
    const done = list.filter((r) => r.status === "done" || r.status === "waiting");
    return {
      done: done.length, failed: list.filter((r) => r.status === "failed").length,
      running: list.filter((r) => r.status === "running").length,
      avg: done.length ? done.reduce((a, r) => a + r.ms, 0) / done.length / 1000 : 0,
      revisions: list.reduce((a, r) => a + r.retries, 0),
    };
  }, [list]);
  const open = list.find((r) => r.id === openId);
  const selected = node ? states[node] : null;

  return (
    <Page crumbs={[{ label: "Lab" }, { label: "Agent runs" }]}>
      {runs.isLoading ? <div className="p-6"><Skeleton className="h-96" /></div> : !list.length ? (
        <Empty icon={<Bot size={18} />} title="No agent runs yet" body="Every draft is a LangGraph run on your Mac. Start one from the People page and watch it here."
          action={<Link href="/people" className="underline">Go to People</Link>} />
      ) : (
        <div className="grid xl:grid-cols-[minmax(0,1fr)_320px] gap-5 p-5 md:p-6">
          <div className="space-y-4 min-w-0">
            <div className="flex items-center gap-2">
              <div className="text-[15px] font-semibold">Run #{openId}</div>
              {open?.person && <span className="text-ink-3">· {open.graph} · {open.person}</span>}
              {open && <Chip className="ml-auto" tone={open.status === "failed" ? "red" : open.status === "waiting" ? "purple" : open.status === "running" ? "accent" : "green"}>{open.status}</Chip>}
            </div>
            <div className="dot-grid rounded-xl"><RunCanvas events={events} height={330} onSelect={setNode} selected={node} /></div>
            <div className="grid md:grid-cols-2 gap-4">
              <RunLog events={events} />
              <Card className="p-4 min-h-[180px]">
                <SectionTitle>{node ? `Node · ${node}` : "Inspect a node"}</SectionTitle>
                {!node && <div className="text-ink-3 text-[13px]">Click a node on the canvas to see what it produced.</div>}
                {node && !selected && <div className="text-ink-3 text-[13px]">This node didn&apos;t run.</div>}
                {selected && (
                  <pre className="text-[11.5px] leading-[17px] font-mono bg-surface rounded-lg p-2.5 max-h-[220px] overflow-auto scrollbar-thin whitespace-pre-wrap break-words">
                    {selected.error ?? JSON.stringify(selected.output, null, 2) ?? "-"}
                  </pre>
                )}
              </Card>
            </div>
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2">
              <Stat label="Completed" value={stats.done} tone="green" />
              <Stat label="Failed" value={stats.failed} tone={stats.failed ? "red" : undefined} />
              <Stat label="Avg run time" value={`${stats.avg.toFixed(1)}s`} />
              <Stat label="Self-revisions" value={stats.revisions} sub="truth check sent it back" />
            </div>
            <Card className="overflow-hidden">
              <div className="px-4 py-2.5 text-[13px] font-medium border-b border-line-subtle">Run history</div>
              <div className="max-h-[440px] overflow-y-auto scrollbar-thin">
                {list.map((r) => (
                  <button key={r.id} onClick={() => { setOpenId(r.id); setNode(null); }}
                    className={cn("w-full flex items-center gap-2 px-4 h-10 text-left text-[13px] border-b border-line-subtle", openId === r.id ? "bg-surface-2" : "hover:bg-surface")}>
                    {ICON[r.status] ?? ICON.done}
                    <span className="font-medium">#{r.id}</span>
                    <span className="text-ink-3 truncate">{r.graph} · {r.person}</span>
                    <span className="ml-auto text-[11.5px] text-ink-4 tabular-nums">{(r.ms / 1000).toFixed(1)}s</span>
                  </button>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}
    </Page>
  );
}

export default function RunsPage() {
  return <Suspense><RunsInner /></Suspense>;
}
