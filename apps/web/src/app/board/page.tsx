"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Clock, KanbanSquare, Mail, PenLine, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Avatar, Button, Chip, Dot, Empty, Skeleton, STAGE_META, cn } from "@/components/ui";
import { get, send } from "@/lib/api";

type Card = {
  person_id: number; name: string; role: string; company: string; domain: string; last_event: string | null;
  last_at: string | null; age_days: number; subject: string; draft_id: number | null; draft_status: string | null; follow_up_due: boolean;
};
type Board = { columns: Record<string, Card[]>; order: string[] };

export default function BoardPage() {
  const qc = useQueryClient();
  const board = useQuery({ queryKey: ["board"], queryFn: () => get<Board>("/outreach/board"), refetchInterval: 15_000 });
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const move = useMutation({
    mutationFn: ({ id, stage }: { id: number; stage: string }) => send(`/outreach/${id}/stage`, "POST", { stage }),
    onSuccess: () => qc.invalidateQueries(),
    onError: (e) => toast.error((e as Error).message),
  });
  const sync = useMutation({
    mutationFn: () => send<{ checked: number; new_replies: number; skipped?: string }>("/outreach/sync-replies", "POST"),
    onSuccess: (r) => { toast(r.skipped ?? `Checked ${r.checked} threads · ${r.new_replies} new repl${r.new_replies === 1 ? "y" : "ies"}`); qc.invalidateQueries(); },
    onError: (e) => toast.error((e as Error).message),
  });

  const total = board.data ? Object.values(board.data.columns).flat().length : 0;
  return (
    <Page full crumbs={[{ label: "Outreach" }, { label: "Pipeline" }]}
      actions={<Button icon={<RefreshCw size={14} className={sync.isPending ? "animate-spin" : ""} />} onClick={() => sync.mutate()}>Check replies</Button>}>
      {board.isLoading ? (
        <div className="p-5 grid grid-cols-5 gap-3">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-80" />)}</div>
      ) : !total ? (
        <Empty icon={<KanbanSquare size={18} />} title="Your pipeline is empty" body="Draft and send a few emails and they'll show up here, moving as replies come in."
          action={<Link href="/people"><Button variant="primary">Find people</Button></Link>} />
      ) : (
        <div className="h-full overflow-x-auto scrollbar-thin dot-grid">
          <div className="flex gap-3 p-4 md:p-5 min-w-max h-full">
            {board.data!.order.map((stage) => {
              const cards = board.data!.columns[stage] ?? [];
              return (
                <div key={stage}
                  onDragOver={(e) => { e.preventDefault(); setOver(stage); }} onDragLeave={() => setOver(null)}
                  onDrop={() => { if (dragging) move.mutate({ id: dragging, stage }); setDragging(null); setOver(null); }}
                  className={cn("w-[272px] shrink-0 rounded-xl border bg-surface/90 flex flex-col transition-colors", over === stage ? "border-accent-line bg-accent-soft/40" : "border-line")}>
                  <div className="flex items-center gap-2 h-10 px-3">
                    <Dot className={STAGE_META[stage]?.dot} /><span className="font-medium text-[13.5px]">{STAGE_META[stage]?.label}</span>
                    <span className="h-[18px] min-w-[18px] px-1 grid place-items-center rounded-md bg-surface-2 text-[11px] text-ink-3">{cards.length}</span>
                  </div>
                  <div className="flex-1 overflow-y-auto scrollbar-thin px-2 pb-2 space-y-2">
                    {cards.map((c, i) => (
                      <motion.div key={c.person_id} layout initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.02 }}
                        draggable onDragStart={() => setDragging(c.person_id)} onDragEnd={() => setDragging(null)}
                        className={cn("rounded-xl border border-line bg-canvas p-3 shadow-xs cursor-grab active:cursor-grabbing hover:border-[#d5d9df]", dragging === c.person_id && "opacity-50")}>
                        <Link href={`/people?open=${c.person_id}`} className="flex items-center gap-2 font-medium hover:underline underline-offset-2">
                          <Avatar name={c.company} size={18} square />{c.company}
                        </Link>
                        <div className="mt-2 space-y-1.5 text-[12.5px] text-ink-2">
                          <div className="flex items-center gap-2"><Avatar name={c.name} size={16} /><span className="truncate">{c.name}</span></div>
                          {c.subject && <div className="flex items-center gap-2 text-ink-3"><Mail size={13} className="shrink-0 text-ink-4" /><span className="truncate">{c.subject}</span></div>}
                        </div>
                        <div className="mt-2.5 pt-2 border-t border-line-subtle flex items-center gap-2 text-[11.5px] text-ink-4">
                          {c.draft_id && <Link href={`/drafts?open=${c.draft_id}`} className="hover:text-ink-2"><PenLine size={13} /></Link>}
                          {c.follow_up_due && <Chip tone="accent" className="h-[18px] text-[11px]">follow-up due</Chip>}
                          <span className="ml-auto flex items-center gap-1"><Clock size={12} />{c.age_days}d</span>
                        </div>
                      </motion.div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </Page>
  );
}
