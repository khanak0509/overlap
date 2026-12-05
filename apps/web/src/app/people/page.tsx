"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { ArrowDownWideNarrow, Loader2, Search, SlidersHorizontal, Sparkles, Users, X } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { PersonDrawer } from "@/components/people/person-drawer";
import { Page } from "@/components/shell/page";
import { Avatar, Bar, Button, Chip, Dot, EMAIL_META, Empty, Input, REASON_TONE, Skeleton, STAGE_META, cn } from "@/components/ui";
import { get, send, type Breakdown, type PersonRow } from "@/lib/api";

type PeopleResponse = { people: PersonRow[]; weights: Breakdown; total: number };
const WEIGHT_LABELS: Record<keyof Breakdown, string> = { commonality: "Shared background", semantic: "Work fit", preference: "Your preferences", signal: "Hiring signal" };

function ScoreCell({ row }: { row: PersonRow }) {
  return (
    <div className="group relative inline-flex items-center gap-2">
      <div className="w-10"><Bar value={row.score / 100} className={row.score >= 55 ? "bg-[#10b981]" : row.score >= 40 ? "bg-[#f59e0b]" : "bg-ink-4"} /></div>
      <span className="tabular-nums text-ink-2 w-7">{Math.round(row.score)}</span>
      <div className="pointer-events-none absolute left-0 top-7 z-30 w-60 rounded-xl border border-line bg-canvas p-3 shadow-[var(--shadow-pop)] opacity-0 translate-y-1 transition-all duration-150 group-hover:opacity-100 group-hover:translate-y-0">
        <div className="text-[12px] font-medium text-ink-2 mb-2">Score breakdown</div>
        {(Object.keys(WEIGHT_LABELS) as (keyof Breakdown)[]).map((k) => (
          <div key={k} className="grid grid-cols-[96px_1fr_24px] items-center gap-2 text-[11.5px] py-0.5">
            <span className="text-ink-3">{WEIGHT_LABELS[k]}</span><Bar value={row.breakdown[k]} /><span className="text-right tabular-nums">{Math.round(row.breakdown[k] * 100)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Weights({ initial, onClose }: { initial: Breakdown; onClose: () => void }) {
  const qc = useQueryClient();
  const [w, setW] = useState(initial);
  const save = useMutation({
    mutationFn: (v: Breakdown) => send("/ranking/weights", "PUT", v),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["people"] }),
  });
  return (
    <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }}
      className="absolute right-4 top-14 z-30 w-80 rounded-xl border border-line bg-canvas p-4 shadow-[var(--shadow-pop)]">
      <div className="flex items-center justify-between mb-3"><div className="font-medium">Tune ranking</div>
        <button onClick={onClose} className="text-ink-4 hover:text-ink"><X size={15} /></button></div>
      {(Object.keys(WEIGHT_LABELS) as (keyof Breakdown)[]).map((k) => (
        <label key={k} className="block py-1.5">
          <div className="flex justify-between text-[12.5px]"><span className="text-ink-2">{WEIGHT_LABELS[k]}</span><span className="tabular-nums text-ink-3">{w[k].toFixed(2)}</span></div>
          <input type="range" min={0} max={1} step={0.05} value={w[k]} className="w-full accent-[#e8890c]"
            onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} onMouseUp={() => save.mutate(w)} onTouchEnd={() => save.mutate(w)} />
        </label>
      ))}
      <div className="mt-2 text-[11.5px] text-ink-4">Ranking is a transparent weighted sum. No black box: hover any score to see why.</div>
    </motion.div>
  );
}

function PeopleInner() {
  const qc = useQueryClient();
  const router = useRouter();
  const params = useSearchParams();
  const people = useQuery({ queryKey: ["people"], queryFn: () => get<PeopleResponse>("/people") });
  const [q, setQ] = useState("");
  const [stage, setStage] = useState<string>("all");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [openId, setOpenId] = useState<number | null>(null);
  const [tuning, setTuning] = useState(false);

  useEffect(() => {
    const id = params.get("open");
    if (id) setOpenId(Number(id));
  }, [params]);

  const rows = useMemo(() => {
    const term = q.trim().toLowerCase();
    return (people.data?.people ?? []).filter((p) =>
      (stage === "all" || (stage === "new" ? p.stage === "new" : p.stage !== "new")) &&
      (!term || `${p.name} ${p.role} ${p.company.name} ${p.company.sector} ${p.reasons.map((r) => r.label).join(" ")}`.toLowerCase().includes(term)));
  }, [people.data, q, stage]);

  const batch = useMutation({
    mutationFn: (ids: number[]) => send<{ created: number[]; skipped: number[] }>("/drafts/batch", "POST", { person_ids: ids }),
    onSuccess: (r) => {
      toast.success(`Drafting ${r.created.length} emails locally`, { description: r.skipped.length ? `${r.skipped.length} already have a draft in progress.` : "Open Review & send to watch them land." });
      setSelected(new Set());
      qc.invalidateQueries();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const close = () => { setOpenId(null); router.replace("/people"); };
  const hasProfile = (people.data?.people ?? []).some((p) => p.reasons.some((r) => r.user_fact_id));

  return (
    <Page crumbs={[{ label: "People" }, { label: "Ranked for you" }]}
      actions={<>
        <Button variant="ghost" icon={<SlidersHorizontal size={14} />} onClick={() => setTuning((t) => !t)}>Tune</Button>
        <Button variant="primary" icon={<Sparkles size={14} />} disabled={batch.isPending || !rows.length}
          onClick={() => batch.mutate(rows.filter((r) => r.stage === "new").slice(0, 5).map((r) => r.id))}>Draft top 5</Button>
      </>}>
      <AnimatePresence>{tuning && people.data && <Weights initial={people.data.weights} onClose={() => setTuning(false)} />}</AnimatePresence>
      <div className="flex flex-wrap items-center gap-2 px-4 md:px-5 py-2.5 border-b border-line-subtle">
        <div className="relative w-full sm:w-72">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-4" />
          <Input className="pl-8 h-8" placeholder="Search people, companies, connections…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {[["all", "All"], ["new", "Not contacted"], ["contacted", "Contacted"]].map(([v, l]) => (
          <button key={v} onClick={() => setStage(v)} className={cn("h-7 px-2.5 rounded-lg text-[13px] font-medium", stage === v ? "bg-surface-2 text-ink" : "text-ink-3 hover:text-ink-2")}>{l}</button>
        ))}
        <span className="ml-auto text-[12.5px] text-ink-4 flex items-center gap-1"><ArrowDownWideNarrow size={13} /> {rows.length} of {people.data?.total ?? 0} founders · sorted by match</span>
      </div>
      {!hasProfile && people.data && (
        <div className="mx-4 md:mx-5 mt-3 rounded-xl border border-accent-line bg-accent-soft/60 px-4 py-2.5 text-[13px] text-[#7a4600] flex items-center gap-2">
          <Sparkles size={14} /> Add your background to rank founders by what you actually share with them.
          <Link href="/onboarding" className="ml-auto font-medium underline underline-offset-2">Add background</Link>
        </div>
      )}
      {people.isLoading ? (
        <div className="p-5 space-y-2">{Array.from({ length: 10 }).map((_, i) => <Skeleton key={i} className="h-9" />)}</div>
      ) : !rows.length ? (
        <Empty icon={<Users size={18} />} title="No one matches" body="Try a different search or filter." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-[13.5px] border-separate border-spacing-0">
            <thead className="sticky top-0 z-10 bg-canvas">
              <tr className="text-left text-[12px] text-ink-3">
                {["", "#", "Person", "Company", "Connection", "Match", "Email", "Status"].map((h, i) => (
                  <th key={i} className={cn("font-medium h-9 px-3 border-b border-line", i === 0 && "w-10 sticky left-0 bg-canvas")}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((p, idx) => (
                <motion.tr key={p.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(idx, 12) * 0.02 }}
                  onClick={() => setOpenId(p.id)}
                  className={cn("group cursor-pointer h-11 hover:bg-surface", selected.has(p.id) && "bg-accent-soft/40")}>
                  <td className="px-3 border-b border-line-subtle sticky left-0 bg-inherit" onClick={(e) => { e.stopPropagation(); toggle(p.id); }}>
                    <input type="checkbox" readOnly checked={selected.has(p.id)} className="accent-[#e8890c] size-3.5" aria-label={`Select ${p.name}`} />
                  </td>
                  <td className="px-3 border-b border-line-subtle text-ink-4 tabular-nums w-10">{p.rank}</td>
                  <td className="px-3 border-b border-line-subtle">
                    <div className="flex items-center gap-2 min-w-0">
                      <Avatar name={p.name} size={22} />
                      <div className="min-w-0"><div className="font-medium truncate">{p.name}</div><div className="text-[12px] text-ink-3 truncate max-w-[220px]">{p.role}</div></div>
                    </div>
                  </td>
                  <td className="px-3 border-b border-line-subtle">
                    <div className="flex items-center gap-2"><Avatar name={p.company.name} size={18} square /><span className="truncate max-w-[160px]">{p.company.name}</span>
                      {p.company.yc_batch && <span className="text-[11px] text-[#c2410c] font-medium">YC</span>}</div>
                    <div className="text-[12px] text-ink-4 truncate max-w-[200px]">{p.company.sector}{p.company.city ? ` · ${p.company.city}` : ""}</div>
                  </td>
                  <td className="px-3 border-b border-line-subtle">
                    <div className="flex flex-wrap gap-1 max-w-[320px]">
                      {p.reasons.slice(0, 2).map((r, i) => <Chip key={i} tone={REASON_TONE[r.kind] ?? "neutral"}>{r.label}</Chip>)}
                      {p.reasons.length > 2 && <span className="text-[12px] text-ink-4 self-center">+{p.reasons.length - 2}</span>}
                      {!p.reasons.length && <span className="text-ink-4 text-[12.5px]">-</span>}
                    </div>
                  </td>
                  <td className="px-3 border-b border-line-subtle"><ScoreCell row={p} /></td>
                  <td className="px-3 border-b border-line-subtle">
                    {p.email ? <Chip tone={EMAIL_META[p.email.status]?.tone}>{EMAIL_META[p.email.status]?.label}</Chip> : <span className="text-ink-4 text-[12.5px]">not found yet</span>}
                  </td>
                  <td className="px-3 border-b border-line-subtle">
                    <span className="inline-flex items-center gap-1.5 text-[12.5px] text-ink-2"><Dot className={STAGE_META[p.stage]?.dot} />{STAGE_META[p.stage]?.label}</span>
                  </td>
                </motion.tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <AnimatePresence>
        {selected.size > 0 && (
          <motion.div initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 20, opacity: 0 }}
            className="fixed bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 z-30 flex items-center gap-3 rounded-xl bg-ink text-white pl-4 pr-2 py-2 shadow-[var(--shadow-pop)]">
            <span className="text-[13.5px]">{selected.size} selected</span>
            <button onClick={() => setSelected(new Set())} className="text-white/60 hover:text-white text-[13px]">Clear</button>
            <Button size="sm" className="bg-white text-ink border-white hover:bg-white/90" disabled={batch.isPending || selected.size > 25}
              icon={batch.isPending ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
              onClick={() => batch.mutate([...selected])}>Draft {selected.size} emails</Button>
          </motion.div>
        )}
      </AnimatePresence>
      <PersonDrawer personId={openId} onClose={close} />
    </Page>
  );
}

export default function PeoplePage() {
  return <Suspense><PeopleInner /></Suspense>;
}
