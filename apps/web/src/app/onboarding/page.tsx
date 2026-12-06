"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { Check, ChevronDown, FileUp, Loader2, Plus, Sparkles, Trash2, UploadCloud } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Button, Chip, Input, SectionTitle, Skeleton, Textarea, cn, type Tone } from "@/components/ui";
import { get, send, type ProfilePayload, type UserFact } from "@/lib/api";

const KIND_META: Record<string, { label: string; tone: Tone }> = {
  education: { label: "Education", tone: "green" },
  school: { label: "School", tone: "green" },
  experience: { label: "Companies", tone: "blue" },
  project: { label: "Projects", tone: "purple" },
  achievement: { label: "Achievements", tone: "accent" },
  hometown: { label: "Hometown", tone: "yellow" },
  location: { label: "Lives in", tone: "yellow" },
  interest: { label: "Interests", tone: "purple" },
  goal: { label: "Wants to build", tone: "accent" },
  skill: { label: "Skills", tone: "neutral" },
  link: { label: "Links", tone: "neutral" },
};
const ORDER = ["education", "school", "experience", "project", "achievement", "hometown", "location", "interest", "goal", "skill", "link"];

const SECTORS = [
  { value: "ai", label: "AI / LLM / agents" },
  { value: "devtools", label: "Dev tools & infra" },
  { value: "fintech", label: "Fintech / SaaS" },
  { value: "consumer", label: "Consumer / career-tech" },
];
const STAGES = ["pre-seed", "seed", "series-a", "series-b", "series-c+"];
const CITIES = ["Bengaluru", "Delhi", "Gurugram", "Noida", "Mumbai", "Pune", "Hyderabad", "Chennai"];

type Answers = {
  hometown: string; current_city: string; school: string; interests: string; goal: string;
  sectors: string[]; stages: string[]; cities: string[]; remote_ok: boolean;
};
const EMPTY: Answers = { hometown: "", current_city: "", school: "", interests: "", goal: "", sectors: ["ai"], stages: ["seed", "series-a"], cities: [], remote_ok: true };

function Toggle({ on, children, onClick }: { on: boolean; children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className={cn("h-7 px-2.5 rounded-full border text-[13px] font-medium transition-colors",
        on ? "bg-ink text-white border-ink" : "bg-canvas text-ink-2 border-line hover:border-[#cfd4da]")}>
      {on && <Check size={12} className="inline -mt-0.5 mr-1" />}{children}
    </button>
  );
}

const RICH = new Set(["education", "experience", "project", "achievement"]);
const DOT: Record<Tone, string> = {
  green: "bg-green", blue: "bg-blue", purple: "bg-purple", accent: "bg-accent", yellow: "bg-yellow", red: "bg-red", neutral: "bg-ink-4",
};

function splitDetail(fact: UserFact): { meta: string; points: string[] } {
  const parts = (fact.detail || "").split(" · ").map((p) => p.trim()).filter(Boolean);
  const isMeta = (p: string) => p.length < 60 && !/[.;]\s/.test(p) && !p.endsWith(".");
  const meta = parts.filter(isMeta);
  const prose = parts.filter((p) => !isMeta(p)).join(" ");
  const points = prose.split(/(?<=[.;])\s+(?=[A-Z0-9])/).map((p) => p.trim()).filter(Boolean);
  return { meta: meta.join(" · "), points };
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button onClick={(e) => { e.stopPropagation(); onClick(); }} aria-label={`Remove ${label}`}
      className="shrink-0 h-6 w-6 grid place-items-center rounded-md text-ink-4 opacity-0 group-hover:opacity-100 focus:opacity-100 hover:bg-red-bg hover:text-red transition">
      <Trash2 size={12} />
    </button>
  );
}

function FactRow({ fact, tone, onDelete }: { fact: UserFact; tone: Tone; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const { meta, points } = splitDetail(fact);
  const expandable = points.length > 0;
  const [name, tagline] = fact.value.split(/\s+[–—-]\s+/, 2);
  const sub = [tagline, meta, fact.source === "manual" ? "added by you" : ""].filter(Boolean).join(" · ");
  return (
    <motion.div layout="position" initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, height: 0 }}
      transition={{ duration: 0.18 }} className="group rounded-lg border border-line bg-canvas hover:border-[#d5dae1] transition-colors">
      <div role={expandable ? "button" : undefined} tabIndex={expandable ? 0 : undefined}
        onClick={() => expandable && setOpen(!open)} onKeyDown={(e) => expandable && e.key === "Enter" && setOpen(!open)}
        className={cn("flex items-start gap-2.5 px-3 py-2.5", expandable && "cursor-pointer")}>
        <span className={cn("mt-[7px] h-1.5 w-1.5 rounded-full shrink-0", DOT[tone])} />
        <div className="min-w-0 flex-1">
          <div className="text-[13px] font-medium text-ink leading-snug break-words">{name}</div>
          {sub && <div className="text-[12px] text-ink-3 mt-0.5 break-words">{sub}</div>}
          {expandable && !open && <div className="text-[12px] text-ink-4 mt-0.5 line-clamp-1">{points[0]}</div>}
        </div>
        {expandable && <ChevronDown size={14} className={cn("mt-1 shrink-0 text-ink-4 transition-transform", open && "rotate-180")} />}
        <RemoveButton label={fact.value} onClick={onDelete} />
      </div>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }} className="overflow-hidden">
            <ul className="px-3 pb-3 pl-[26px] space-y-1.5">
              {points.map((p, i) => (
                <li key={i} className="text-[12.5px] text-ink-2 leading-relaxed list-none relative pl-3 before:content-[''] before:absolute before:left-0 before:top-[9px] before:h-1 before:w-1 before:rounded-full before:bg-ink-4">{p}</li>
              ))}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

function prettyLink(url: string) {
  return url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
}

function FactChip({ fact, tone, onDelete }: { fact: UserFact; tone: Tone; onDelete: () => void }) {
  const label = fact.kind === "link" ? prettyLink(fact.value) : fact.value;
  return (
    <motion.div layout initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.92 }}
      transition={{ duration: 0.18 }} className="group inline-flex max-w-full min-w-0">
      <Chip tone={tone} className="h-auto min-h-[24px] py-1 max-w-full min-w-0 whitespace-normal text-left">
        {fact.kind === "link"
          ? <a href={fact.value} target="_blank" rel="noreferrer" className="break-all hover:underline">{label}</a>
          : <span className="break-words min-w-0">{label}</span>}
        {fact.source === "manual" && <span className="opacity-60 shrink-0">· you</span>}
        <button onClick={onDelete} aria-label={`Remove ${fact.value}`} className="ml-0.5 shrink-0 opacity-0 group-hover:opacity-70 hover:!opacity-100 focus:opacity-100 transition-opacity">
          <Trash2 size={11} />
        </button>
      </Chip>
    </motion.div>
  );
}

export default function OnboardingPage() {
  const qc = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => get<ProfilePayload>("/profile") });
  const [answers, setAnswers] = useState<Answers>(EMPTY);
  const [dragging, setDragging] = useState(false);
  const [newFact, setNewFact] = useState({ kind: "project", value: "", detail: "" });
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const a = profile.data?.profile.answers as Partial<Answers> | undefined;
    if (a && Object.keys(a).length) setAnswers({ ...EMPTY, ...a });
  }, [profile.data]);

  const upload = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return send<ProfilePayload>("/profile/upload", "POST", fd);
    },
    onSuccess: (data) => {
      qc.setQueryData(["profile"], data);
      qc.invalidateQueries({ queryKey: ["people"] });
      toast.success("Read your CV", { description: `${Object.values(data.facts).flat().length} facts extracted. Check them on the right.` });
    },
    onError: (e) => toast.error("Couldn't read the CV", { description: (e as Error).message }),
  });
  const saveAnswers = useMutation({
    mutationFn: () => send<ProfilePayload>("/profile/answers", "PUT", answers),
    onSuccess: (data) => {
      qc.setQueryData(["profile"], data);
      qc.invalidateQueries({ queryKey: ["people"] });
      toast.success("Saved. Rankings updated.");
    },
    onError: (e) => toast.error((e as Error).message),
  });
  const addFact = useMutation({
    mutationFn: () => send<UserFact>("/profile/facts", "POST", newFact),
    onSuccess: () => {
      setNewFact({ ...newFact, value: "", detail: "" });
      qc.invalidateQueries({ queryKey: ["profile"] });
      qc.invalidateQueries({ queryKey: ["people"] });
    },
  });
  const deleteFact = useMutation({
    mutationFn: (id: number) => send(`/profile/facts/${id}`, "DELETE"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profile"] }),
  });

  const onFile = (file?: File | null) => file && upload.mutate(file);
  const facts = profile.data?.facts ?? {};
  const total = Object.values(facts).flat().length;
  const set = <K extends keyof Answers>(k: K, v: Answers[K]) => setAnswers((a) => ({ ...a, [k]: v }));
  const toggle = (k: "sectors" | "stages" | "cities", v: string) =>
    set(k, answers[k].includes(v) ? answers[k].filter((x) => x !== v) : [...answers[k], v]);

  return (
    <Page crumbs={[{ label: "Your background" }]}
      actions={total > 0 && <Link href="/people"><Button variant="primary" icon={<Sparkles size={14} />}>See who to reach out to</Button></Link>}>
      <div className="grid lg:grid-cols-[minmax(0,1fr)_420px] min-h-full">
        <div className="px-5 md:px-10 py-8 max-w-[720px] w-full mx-auto space-y-10">
          <section>
            <div className="text-[12px] font-medium text-ink-4 mb-1">Step 1</div>
            <h1 className="text-[26px] font-semibold tracking-[-0.02em]">Add your background</h1>
            <p className="mt-1 text-ink-3 max-w-lg">Overlap reads your CV with a model running on this Mac, pulls out the facts it can use, and shows you exactly what it read.</p>
            <div
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); onFile(e.dataTransfer.files?.[0]); }}
              onClick={() => fileRef.current?.click()}
              className={cn("mt-5 cursor-pointer rounded-xl border border-dashed px-6 py-10 grid place-items-center text-center transition-colors",
                dragging ? "border-accent bg-accent-soft/50" : "border-[#d3d8de] bg-surface hover:bg-surface-2")}>
              <input ref={fileRef} type="file" accept=".pdf,.docx,.txt" hidden onChange={(e) => onFile(e.target.files?.[0])} />
              {upload.isPending ? (
                <div className="flex flex-col items-center gap-2 text-ink-2">
                  <Loader2 className="animate-spin" size={22} />
                  <div className="font-medium">Reading your CV locally…</div>
                  <div className="text-[12.5px] text-ink-4">Extracting education, companies, projects and skills. Usually 20 to 60 seconds.</div>
                </div>
              ) : (
                <>
                  <div className="grid place-items-center size-10 rounded-xl bg-canvas border border-line shadow-xs mb-3"><UploadCloud size={18} className="text-ink-2" /></div>
                  <div className="font-medium">{profile.data?.has_cv ? "Upload a newer CV" : "Drop your CV here"}</div>
                  <div className="text-[12.5px] text-ink-4 mt-0.5">PDF or DOCX · stays on your machine</div>
                </>
              )}
            </div>
          </section>

          <section>
            <div className="text-[12px] font-medium text-ink-4 mb-1">Step 2</div>
            <h2 className="text-[18px] font-semibold tracking-[-0.01em]">A few things a CV doesn&apos;t say</h2>
            <p className="mt-1 text-ink-3">Shared roots get replies. These are only used to find real overlap with founders.</p>
            <div className="mt-5 grid sm:grid-cols-2 gap-4">
              <label className="space-y-1.5"><span className="text-[13px] font-medium text-ink-2">Where did you grow up?</span>
                <Input placeholder="e.g. Jaipur" value={answers.hometown} onChange={(e) => set("hometown", e.target.value)} /></label>
              <label className="space-y-1.5"><span className="text-[13px] font-medium text-ink-2">Where do you live now?</span>
                <Input placeholder="e.g. Jodhpur" value={answers.current_city} onChange={(e) => set("current_city", e.target.value)} /></label>
              <label className="space-y-1.5 sm:col-span-2"><span className="text-[13px] font-medium text-ink-2">Which school did you go to?</span>
                <Input placeholder="e.g. Delhi Public School, Jaipur" value={answers.school} onChange={(e) => set("school", e.target.value)} /></label>
              <label className="space-y-1.5 sm:col-span-2"><span className="text-[13px] font-medium text-ink-2">What do you spend real time on outside work?</span>
                <Input placeholder="comma separated · open source, chess, running, quizzing" value={answers.interests} onChange={(e) => set("interests", e.target.value)} /></label>
              <label className="space-y-1.5 sm:col-span-2"><span className="text-[13px] font-medium text-ink-2">What do you want to build next?</span>
                <Textarea rows={3} placeholder="e.g. Evals and RL environments for agents that actually fix things" value={answers.goal} onChange={(e) => set("goal", e.target.value)} /></label>
            </div>
            <div className="mt-6 space-y-4">
              <div><div className="text-[13px] font-medium text-ink-2 mb-2">Kinds of startups</div>
                <div className="flex flex-wrap gap-1.5">{SECTORS.map((s) => <Toggle key={s.value} on={answers.sectors.includes(s.value)} onClick={() => toggle("sectors", s.value)}>{s.label}</Toggle>)}</div></div>
              <div><div className="text-[13px] font-medium text-ink-2 mb-2">Stage</div>
                <div className="flex flex-wrap gap-1.5">{STAGES.map((s) => <Toggle key={s} on={answers.stages.includes(s)} onClick={() => toggle("stages", s)}>{s}</Toggle>)}</div></div>
              <div><div className="text-[13px] font-medium text-ink-2 mb-2">Cities</div>
                <div className="flex flex-wrap gap-1.5">
                  {CITIES.map((c) => <Toggle key={c} on={answers.cities.includes(c)} onClick={() => toggle("cities", c)}>{c}</Toggle>)}
                  <Toggle on={answers.remote_ok} onClick={() => set("remote_ok", !answers.remote_ok)}>Remote is fine</Toggle>
                </div></div>
            </div>
            <Button className="mt-6" variant="primary" onClick={() => saveAnswers.mutate()} disabled={saveAnswers.isPending}
              icon={saveAnswers.isPending ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}>Save answers</Button>
          </section>
        </div>

        <aside className="border-t lg:border-t-0 lg:border-l border-line bg-surface px-5 py-8 lg:sticky lg:top-0 lg:h-[calc(100dvh-48px)] lg:overflow-y-auto overflow-x-hidden min-w-0 scrollbar-thin">
          <SectionTitle action={<span className="text-[12px] text-ink-4">{total} facts</span>}>What Overlap read</SectionTitle>
          <p className="text-[12.5px] text-ink-4 mb-4">Everything here is used for matching and drafting. Wrong? Remove it. Missing? Add it.</p>
          {profile.isLoading || upload.isPending ? (
            <div className="space-y-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-6" />)}</div>
          ) : total === 0 ? (
            <div className="rounded-xl border border-dashed border-line bg-canvas px-4 py-8 text-center text-ink-3">
              <FileUp size={18} className="mx-auto mb-2 text-ink-4" />Upload your CV and the facts will appear here.
            </div>
          ) : (
            <div className="space-y-5">
              {ORDER.filter((k) => facts[k]?.length).map((kind) => (
                <div key={kind}>
                  <div className="flex items-center justify-between mb-1.5">
                    <div className="text-[12px] font-medium text-ink-3">{KIND_META[kind]?.label ?? kind}</div>
                    <span className="text-[11px] text-ink-4 tabular-nums">{facts[kind].length}</span>
                  </div>
                  {RICH.has(kind) ? (
                    <div className="space-y-1.5">
                      <AnimatePresence>
                        {facts[kind].map((f) => <FactRow key={f.id} fact={f} tone={KIND_META[kind]?.tone ?? "neutral"} onDelete={() => deleteFact.mutate(f.id)} />)}
                      </AnimatePresence>
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-1.5 min-w-0">
                      <AnimatePresence>
                        {facts[kind].map((f) => <FactChip key={f.id} fact={f} tone={KIND_META[kind]?.tone ?? "neutral"} onDelete={() => deleteFact.mutate(f.id)} />)}
                      </AnimatePresence>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
          <div className="mt-6 rounded-xl border border-line bg-canvas p-3 space-y-2">
            <div className="text-[12.5px] font-medium text-ink-2">Add something the CV missed</div>
            <div className="flex gap-2">
              <select value={newFact.kind} onChange={(e) => setNewFact({ ...newFact, kind: e.target.value })}
                className="h-8 rounded-lg border border-line bg-canvas px-2 text-[13px]">
                {["project", "experience", "education", "achievement", "interest", "link", "skill"].map((k) => <option key={k} value={k}>{KIND_META[k]?.label ?? k}</option>)}
              </select>
              <Input placeholder="e.g. OnCallGym" value={newFact.value} onChange={(e) => setNewFact({ ...newFact, value: e.target.value })} />
            </div>
            <Input placeholder="one-line detail with your best real result (optional)" value={newFact.detail} onChange={(e) => setNewFact({ ...newFact, detail: e.target.value })} />
            <Button size="sm" icon={<Plus size={13} />} disabled={!newFact.value.trim() || addFact.isPending} onClick={() => addFact.mutate()}>Add fact</Button>
          </div>
        </aside>
      </div>
    </Page>
  );
}
