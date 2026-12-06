"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertTriangle, Check, CircleCheck, Eye, Lightbulb, Loader2, Mail, PenLine, RefreshCw, Send, ShieldCheck, Trash2, Wand2,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { ReceiptsBody } from "@/components/drafts/receipts";
import { RunCanvas, RunLog, useRunEvents } from "@/components/runs/canvas";
import { Page } from "@/components/shell/page";
import { Avatar, Button, Card, Chip, Empty, Input, Kbd, SectionTitle, Skeleton, Textarea, cn, type Tone } from "@/components/ui";
import { get, send, type DraftDetail, type DraftRow } from "@/lib/api";

const STATUS: Record<string, { label: string; tone: Tone }> = {
  queued: { label: "Queued", tone: "neutral" }, generating: { label: "Writing…", tone: "accent" },
  review: { label: "Needs review", tone: "purple" }, sending: { label: "Sending…", tone: "accent" },
  sent: { label: "Sent", tone: "blue" }, discarded: { label: "Discarded", tone: "neutral" }, failed: { label: "Failed", tone: "red" },
};
const FILTERS = [["review,queued,generating,sending,failed", "In progress"], ["sent", "Sent"], ["discarded", "Discarded"]] as const;

function Preflight({ d }: { d: DraftDetail }) {
  const c = d.checks ?? {};
  const ready = c.verdict === "ready";
  const rows: [string, React.ReactNode, boolean][] = [
    ["Length", `${c.words ?? 0} words`, (c.words ?? 0) <= 130 && (c.words ?? 0) >= 45],
    ["Avg sentence", `${c.avg_sentence_words ?? 0} words`, (c.avg_sentence_words ?? 0) <= 22],
    ["Personal hooks", `${c.personal_hooks ?? 0} cited`, (c.personal_hooks ?? 0) > 0],
    ["Truth check", c.grounded ? "every claim cited" : `${c.unsupported?.length ?? 0} unsupported`, !!c.grounded],
    ["Spam words", c.spam_words?.length ? c.spam_words.join(", ") : "none", !c.spam_words?.length],
    ["Links", `${c.links ?? 0}`, (c.links ?? 0) <= 3],
  ];
  return (
    <Card className="p-4">
      <div className={cn("flex items-center gap-2 rounded-lg px-3 py-2 mb-3 border", ready ? "bg-green-bg border-green-line text-green" : "bg-yellow-bg border-yellow-line text-yellow")}>
        {ready ? <CircleCheck size={15} /> : <AlertTriangle size={15} />}
        <span className="font-medium">{ready ? "Ready to send" : "Needs a look"}</span>
        {c.edited && <span className="ml-auto text-[11.5px] opacity-80">edited by you</span>}
      </div>
      <div className="space-y-1.5">
        {rows.map(([label, value, ok]) => (
          <div key={label} className="flex items-center gap-2 text-[12.5px]">
            <span className={cn("grid place-items-center size-4 rounded-full", ok ? "bg-green-bg text-green" : "bg-yellow-bg text-yellow")}>{ok ? <Check size={10} /> : "!"}</span>
            <span className="text-ink-3">{label}</span><span className="ml-auto text-ink-2">{value}</span>
          </div>
        ))}
      </div>
      {!!c.issues?.length && <ul className="mt-3 space-y-1 text-[12px] text-yellow list-disc pl-4">{c.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
      <div className="mt-3 pt-3 border-t border-line-subtle text-[11.5px] text-ink-4 flex items-center gap-1.5">
        <ShieldCheck size={12} /> {c.revisions ?? 1} draft{(c.revisions ?? 1) > 1 ? "s" : ""} written · judge {c.judge === "ok" ? "passed" : c.judge || "n/a"}
      </div>
    </Card>
  );
}

function Editor({ id, onNext }: { id: number; onNext: () => void }) {
  const qc = useQueryClient();
  const router = useRouter();
  const detail = useQuery({
    queryKey: ["draft", id], queryFn: () => get<DraftDetail>(`/drafts/${id}`),
    refetchInterval: (q) => (["queued", "generating", "sending"].includes(q.state.data?.status ?? "queued") ? 1500 : false),
  });
  const d = detail.data;
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [instruction, setInstruction] = useState("");
  const lastRun = d?.runs[d.runs.length - 1]?.id ?? null;
  const events = useRunEvents(d && ["queued", "generating", "sending"].includes(d.status) ? lastRun : null, false);

  useEffect(() => { if (d) { setSubject(d.subject); setBody(d.body); } }, [d?.subject, d?.body]);
  useEffect(() => setEditing(false), [id]);

  const refresh = () => { qc.invalidateQueries({ queryKey: ["drafts"] }); qc.invalidateQueries({ queryKey: ["draft", id] }); };
  const save = useMutation({ mutationFn: () => send(`/drafts/${id}`, "PATCH", { subject, body }), onSuccess: () => { setEditing(false); refresh(); } });
  const decide = useMutation({
    mutationFn: (v: { action: string; instruction?: string }) => send(`/drafts/${id}/decision`, "POST", v),
    onSuccess: (_, v) => {
      refresh();
      if (v.action === "send") { toast.success("Sending", { description: "Guarded send: it goes to your own inbox, never to the founder." }); onNext(); }
      if (v.action === "regenerate") toast("Rewriting with your note…");
      if (v.action === "discard") onNext();
      setInstruction("");
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const retry = useMutation({
    mutationFn: () => send<{ id: number }>("/drafts", "POST", { person_id: d?.person.id, kind: d?.kind ?? "outreach" }),
    onSuccess: (n) => { decide.mutate({ action: "discard" }); router.replace(`/drafts?open=${n.id}`); },
    onError: (e) => toast.error((e as Error).message),
  });

  const sendNow = useCallback(async () => {
    if (!d || d.status !== "review") return;
    if (editing) await save.mutateAsync();
    decide.mutate({ action: "send" });
  }, [d, editing, save, decide]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.closest("input,textarea");
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); sendNow(); }
      if (!typing && e.key === "e" && d?.status === "review") { e.preventDefault(); setEditing(true); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sendNow, d?.status]);

  if (!d) return <div className="p-8 space-y-3"><Skeleton className="h-6 w-1/2" /><Skeleton className="h-40" /></div>;
  const busy = ["queued", "generating", "sending"].includes(d.status);
  const addPs = () => {
    const idea = d.proof_of_work.trim().replace(/\.$/, "");
    const ps = /^(I|I'd|I'll|I can|I could)\b/.test(idea)
      ? `\n\nP.S. ${idea}, if that's useful.`
      : `\n\nP.S. Happy to put together ${idea.replace(/^an? /i, (m) => m.toLowerCase())} if that's useful.`;
    setBody((b) => b.replace(/\n\nThanks/, `${ps}\n\nThanks`));
    setEditing(true);
  };

  return (
    <div className={cn("grid gap-6 p-5 md:p-8 max-w-[1200px]", !busy && "min-[1440px]:grid-cols-[minmax(0,1fr)_300px]")}>
      <div className="min-w-0 space-y-5">
        <div className="flex items-start gap-3">
          <Avatar name={d.person.name} size={36} />
          <div className="min-w-0">
            <div className="text-[16px] font-semibold">{d.person.name}</div>
            <div className="text-ink-3 text-[13px]">{d.person.role} · {d.company.name}</div>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <Chip tone={STATUS[d.status]?.tone}>{STATUS[d.status]?.label}</Chip>
            {d.kind === "follow_up" && <Chip tone="blue">Follow-up</Chip>}
            <Link href={`/people?open=${d.person.id}`}><Button size="sm" variant="ghost" icon={<Eye size={13} />}>Profile</Button></Link>
          </div>
        </div>

        {busy && (
          <div className="space-y-3">
            <RunCanvas events={events} height={340} />
            <RunLog events={events} />
          </div>
        )}
        {d.status === "failed" && (
          <Card className="p-4 border-red-line bg-red-bg/40">
            <div className="text-red font-medium">This draft failed</div>
            <div className="text-[12.5px] text-ink-2 mt-1">{d.error}</div>
            <div className="text-[12.5px] text-ink-3 mt-2">Most often the model isn&apos;t pulled or Ollama isn&apos;t running. Check <Link href="/settings" className="underline">Settings</Link>.</div>
            <div className="flex gap-2 mt-3">
              <Button size="sm" icon={<RefreshCw size={13} />} onClick={() => retry.mutate()}>Try again</Button>
              <Button size="sm" variant="ghost" icon={<Trash2 size={13} />} onClick={() => decide.mutate({ action: "discard" })}>Discard</Button>
            </div>
          </Card>
        )}

        {(d.status === "review" || d.status === "sent" || d.status === "discarded") && (
          <Card className="overflow-hidden">
            <div className="px-5 py-3 border-b border-line-subtle flex items-center gap-2 text-[13px]">
              <Mail size={14} className="text-ink-4" />
              {editing ? <Input value={subject} onChange={(e) => setSubject(e.target.value)} className="h-7" /> : <span className="font-medium">{d.subject}</span>}
              {d.status === "review" && !editing && (
                <Button size="sm" variant="ghost" className="ml-auto" icon={<PenLine size={13} />} onClick={() => setEditing(true)}>Edit <Kbd>E</Kbd></Button>
              )}
            </div>
            <div className="px-5 py-5">
              {editing ? (
                <Textarea autoFocus rows={16} value={body} onChange={(e) => setBody(e.target.value)} className="font-[inherit] text-[14.5px] leading-[24px] border-0 shadow-none focus:ring-0 px-0" />
              ) : d.checks?.edited ? (
                <div className="whitespace-pre-wrap text-[14.5px] leading-[24px]">{d.body}</div>
              ) : (
                <ReceiptsBody body={d.body} sentences={d.sentences} citations={d.citations} unsupported={d.checks?.unsupported ?? []} />
              )}
            </div>
            {!editing && !d.checks?.edited && (
              <div className="px-5 py-2.5 border-t border-line-subtle bg-surface text-[11.5px] text-ink-4 flex flex-wrap gap-x-4 gap-y-1">
                <span className="flex items-center gap-1.5"><span className="w-4 h-[2px] rounded bg-[#9fd8b8]" />fact about them, with source</span>
                <span className="flex items-center gap-1.5"><span className="w-4 h-[2px] rounded bg-[#c9b8f6]" />fact from your profile</span>
                <span>Hover any underlined line to see its receipt.</span>
              </div>
            )}
            {editing && (
              <div className="px-5 py-3 border-t border-line-subtle flex gap-2 justify-end">
                <Button size="sm" variant="ghost" onClick={() => { setEditing(false); setSubject(d.subject); setBody(d.body); }}>Cancel</Button>
                <Button size="sm" onClick={() => save.mutate()} disabled={save.isPending}>Save edits</Button>
              </div>
            )}
          </Card>
        )}

        {d.status === "review" && (
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" icon={decide.isPending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />} onClick={sendNow} disabled={decide.isPending}>
              Send test <span className="ml-1 opacity-70 text-[12px]">⌘↵</span>
            </Button>
            <div className="flex items-center gap-1.5 flex-1 min-w-[260px]">
              <Input placeholder="Rewrite with a note… e.g. more casual, mention OnCallGym" value={instruction} onChange={(e) => setInstruction(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && instruction.trim() && decide.mutate({ action: "regenerate", instruction })} />
              <Button icon={<RefreshCw size={14} />} onClick={() => decide.mutate({ action: "regenerate", instruction })} disabled={decide.isPending}>Rewrite</Button>
            </div>
            <Button variant="danger" icon={<Trash2 size={14} />} onClick={() => decide.mutate({ action: "discard" })}>Discard</Button>
          </div>
        )}
        {d.status === "sent" && (
          <div className="text-[12.5px] text-ink-3">Sent to <span className="font-mono">{d.to_address}</span> · {new Date(d.updated_at).toLocaleString()}. Replies are picked up automatically.</div>
        )}
      </div>

      <div className="space-y-4">
        {d.status !== "queued" && d.status !== "generating" && <Preflight d={d} />}
        {!!d.proof_of_work && d.status === "review" && (
          <Card className="p-4">
            <SectionTitle>Proof-of-work idea</SectionTitle>
            <div className="flex gap-2 text-[13px] text-ink-2 leading-[20px]"><Lightbulb size={15} className="shrink-0 mt-0.5 text-accent" />{d.proof_of_work}</div>
            <div className="text-[11.5px] text-ink-4 mt-2">Offering something small and concrete beats asking for a favour. Only add it if you&apos;ll really do it.</div>
            <Button size="sm" className="mt-3" icon={<Wand2 size={13} />} onClick={addPs}>Add as P.S.</Button>
          </Card>
        )}
        {!!d.hooks?.reasons?.length && (
          <Card className="p-4">
            <SectionTitle>What you share</SectionTitle>
            <div className="flex flex-wrap gap-1.5">{d.hooks.reasons.map((r, i) => <Chip key={i} tone={r.kind.startsWith("same") || r.kind === "institution_network" ? "green" : "neutral"}>{r.label}</Chip>)}</div>
            {typeof d.hooks.angle === "string" && <div className="mt-3 text-[12.5px] text-ink-3">Angle: {d.hooks.angle}</div>}
          </Card>
        )}
        {!!d.runs.length && (
          <Link href={`/runs?open=${d.runs[d.runs.length - 1].id}`} className="block text-[12.5px] text-ink-3 hover:text-ink">View agent run →</Link>
        )}
      </div>
    </div>
  );
}

function DraftsInner() {
  const params = useSearchParams();
  const router = useRouter();
  const [filter, setFilter] = useState<string>(FILTERS[0][0]);
  const drafts = useQuery({
    queryKey: ["drafts", filter], queryFn: () => get<DraftRow[]>(`/drafts?status=${filter}`),
    refetchInterval: (q) => (q.state.data?.some((d) => ["queued", "generating", "sending"].includes(d.status)) ? 2000 : 10_000),
  });
  const list = useMemo(() => drafts.data ?? [], [drafts.data]);
  const [openId, setOpenId] = useState<number | null>(null);

  useEffect(() => {
    const id = params.get("open");
    if (id) setOpenId(Number(id));
    else if (!openId && list.length) setOpenId(list[0].id);
  }, [params, list, openId]);

  const move = useCallback((dir: 1 | -1) => {
    const i = list.findIndex((d) => d.id === openId);
    const next = list[Math.max(0, Math.min(list.length - 1, i + dir))];
    if (next) { setOpenId(next.id); router.replace(`/drafts?open=${next.id}`); }
  }, [list, openId, router]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input,textarea")) return;
      if (e.key === "j") move(1);
      if (e.key === "k") move(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [move]);

  return (
    <Page full crumbs={[{ label: "Outreach" }, { label: "Review & send" }]}
      actions={<span className="hidden md:flex items-center gap-1 text-[12px] text-ink-4"><Kbd>J</Kbd><Kbd>K</Kbd> move · <Kbd>E</Kbd> edit · <Kbd>⌘↵</Kbd> send</span>}>
      <div className="grid md:grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)] h-full">
        <div className="border-r border-line flex flex-col min-h-0">
          <div className="flex gap-1 p-2 border-b border-line-subtle">
            {FILTERS.map(([v, l]) => (
              <button key={v} onClick={() => setFilter(v)} className={cn("h-7 px-2.5 rounded-lg text-[13px] font-medium", filter === v ? "bg-surface-2 text-ink" : "text-ink-3 hover:text-ink-2")}>{l}</button>
            ))}
          </div>
          <div className="flex-1 overflow-y-auto scrollbar-thin">
            {drafts.isLoading && <div className="p-3 space-y-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-14" />)}</div>}
            {!drafts.isLoading && !list.length && (
              <Empty icon={<PenLine size={18} />} title="Nothing here" body="Pick people on the People page and draft emails for them."
                action={<Link href="/people"><Button variant="primary">Find people</Button></Link>} />
            )}
            <AnimatePresence initial={false}>
              {list.map((d) => (
                <motion.button layout key={d.id} onClick={() => { setOpenId(d.id); router.replace(`/drafts?open=${d.id}`); }}
                  initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                  className={cn("w-full text-left px-3 py-2.5 border-b border-line-subtle flex gap-2.5 transition-colors",
                    openId === d.id ? "bg-accent-soft/50 shadow-[inset_2px_0_0_#e8890c]" : "hover:bg-surface")}>
                  <Avatar name={d.person.name} size={26} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2"><span className="font-medium truncate">{d.person.name}</span>
                      <Chip className="ml-auto shrink-0" tone={STATUS[d.status]?.tone}>
                        {["queued", "generating", "sending"].includes(d.status) && <Loader2 size={10} className="animate-spin" />}{STATUS[d.status]?.label}
                      </Chip></div>
                    <div className="text-[12px] text-ink-3 truncate">{d.company.name}{d.subject ? ` · ${d.subject}` : ""}</div>
                  </div>
                </motion.button>
              ))}
            </AnimatePresence>
          </div>
        </div>
        <div className="min-h-0 overflow-y-auto scrollbar-thin">
          {openId ? <Editor id={openId} onNext={() => move(1)} /> : <Empty icon={<Mail size={18} />} title="Select a draft" />}
        </div>
      </div>
    </Page>
  );
}

export default function DraftsPage() {
  return <Suspense><DraftsInner /></Suspense>;
}
