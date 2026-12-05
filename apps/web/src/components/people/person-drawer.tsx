"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Briefcase, GitBranch, GraduationCap, Link2, Loader2, MapPin, PenLine, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Avatar, Bar, Button, Chip, Drawer, EMAIL_META, SectionTitle, Skeleton, STAGE_META, Tabs } from "@/components/ui";
import { get, send, type Fact, type PersonDetail, type ProfilePayload } from "@/lib/api";
import { OverlapOrbit } from "./orbit";

const host = (u: string) => {
  try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; }
};

function SourceLink({ url }: { url: string }) {
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-[11.5px] text-ink-4 hover:text-ink-2">
      {host(url)}<ArrowUpRight size={11} />
    </a>
  );
}

function FactRow({ icon, fact }: { icon: React.ReactNode; fact: Fact }) {
  return (
    <div className="flex items-start gap-2.5 py-2 hairline last:shadow-none">
      <span className="mt-0.5 text-ink-4">{icon}</span>
      <div className="min-w-0 flex-1">
        <div className="text-[13.5px] text-ink">{fact.value}</div>
        {fact.detail && <div className="text-[12.5px] text-ink-3">{fact.detail}</div>}
      </div>
      <SourceLink url={fact.source_url} />
    </div>
  );
}

export function PersonDrawer({ personId, onClose }: { personId: number | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"overview" | "facts" | "emails" | "activity">("overview");
  const detail = useQuery({ queryKey: ["person", personId], queryFn: () => get<PersonDetail>(`/people/${personId}`), enabled: personId !== null });
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => get<ProfilePayload>("/profile") });
  const draft = useMutation({
    mutationFn: () => send<{ id: number }>("/drafts", "POST", { person_id: personId }),
    onSuccess: (d) => {
      toast.success("Drafting started", { description: "It runs locally; you can watch every step.", action: { label: "Open", onClick: () => (window.location.href = `/drafts?open=${d.id}`) } });
      qc.invalidateQueries();
    },
    onError: (e) => toast.error((e as Error).message),
  });

  const d = detail.data;
  const best = d?.emails.find((e) => e.is_best);
  return (
    <Drawer open={personId !== null} onClose={onClose}>
      {!d ? (
        <div className="p-6 space-y-3"><Skeleton className="h-8 w-48" /><Skeleton className="h-4 w-72" /><Skeleton className="h-64 w-full mt-6" /></div>
      ) : (
        <>
          <div className="px-5 pt-5 pb-4">
            <div className="flex items-start gap-3">
              <Avatar name={d.person.name} size={40} />
              <div className="min-w-0">
                <div className="text-[18px] font-semibold tracking-[-0.01em]">{d.person.name}</div>
                <div className="text-ink-3">{d.person.role} · <span className="text-ink-2">{d.company.name}</span></div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <Chip tone={STAGE_META[d.person.stage]?.tone}>{STAGE_META[d.person.stage]?.label}</Chip>
                  {best && <Chip tone={EMAIL_META[best.status]?.tone} title={best.reason}>{EMAIL_META[best.status]?.label} email · {Math.round(best.confidence * 100)}%</Chip>}
                  {d.person.location && <Chip icon={<MapPin size={11} />}>{d.person.location}</Chip>}
                  {d.score !== null && <Chip tone="accent">Match {Math.round(d.score)}</Chip>}
                </div>
              </div>
            </div>
            <div className="mt-4 flex gap-2">
              <Button variant="primary" icon={draft.isPending ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                onClick={() => draft.mutate()} disabled={draft.isPending}>Draft email</Button>
              {d.drafts[0] && <Link href={`/drafts?open=${d.drafts[0].id}`}><Button icon={<PenLine size={14} />}>Open last draft</Button></Link>}
              {d.person.links?.linkedin && <a href={d.person.links.linkedin} target="_blank" rel="noreferrer"><Button icon={<Link2 size={14} />}>LinkedIn</Button></a>}
            </div>
          </div>
          <Tabs value={tab} onChange={setTab} items={[
            { value: "overview", label: "Overview" }, { value: "facts", label: "Facts & sources" },
            { value: "emails", label: "Email" }, { value: "activity", label: `Activity${d.events.length ? ` · ${d.events.length}` : ""}` },
          ]} />
          <div className="flex-1 overflow-y-auto scrollbar-thin px-5 py-5 space-y-6">
            {tab === "overview" && (
              <>
                <div className="rounded-xl border border-line dot-grid py-4">
                  <OverlapOrbit you={profile.data?.profile.name ?? "You"} them={d.person.name} reasons={d.reasons} />
                </div>
                <div>
                  <SectionTitle>Why this person</SectionTitle>
                  <div className="space-y-2.5">
                    {(["commonality", "semantic", "preference", "signal"] as const).map((k) => (
                      <div key={k} className="grid grid-cols-[110px_1fr_36px] items-center gap-3 text-[12.5px]">
                        <span className="text-ink-3 capitalize">{k === "semantic" ? "work fit" : k === "signal" ? "hiring signal" : k}</span>
                        <Bar value={d.breakdown[k] ?? 0} />
                        <span className="text-right tabular-nums text-ink-2">{Math.round((d.breakdown[k] ?? 0) * 100)}</span>
                      </div>
                    ))}
                  </div>
                </div>
                {d.person.bio && <div><SectionTitle>About</SectionTitle><p className="text-ink-2 leading-[22px]">{d.person.bio}</p></div>}
                <div>
                  <SectionTitle>Company</SectionTitle>
                  <div className="rounded-xl border border-line p-4">
                    <div className="flex items-center gap-2">
                      <Avatar name={d.company.name} size={22} square />
                      <span className="font-medium">{d.company.name}</span>
                      {d.company.website && <span className="ml-auto"><SourceLink url={d.company.website} /></span>}
                    </div>
                    <p className="mt-2 text-ink-2 leading-[21px]">{d.company.description}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {d.company.sector && <Chip>{d.company.sector}</Chip>}
                      {d.company.stage !== "unknown" && <Chip>{d.company.stage}</Chip>}
                      {d.company.yc_batch && <Chip tone="accent">YC {d.company.yc_batch}</Chip>}
                      {d.company.founded_year && <Chip>Founded {d.company.founded_year}</Chip>}
                      {d.company.city && <Chip icon={<MapPin size={11} />}>{d.company.city}</Chip>}
                      {d.company.github_org && <a href={`https://github.com/${d.company.github_org}`} target="_blank" rel="noreferrer"><Chip icon={<GitBranch size={11} />}>{d.company.github_org}</Chip></a>}
                    </div>
                    {d.company.hiring_signal && <div className="mt-3 rounded-lg bg-green-bg/70 border border-green-line px-3 py-2 text-[12.5px] text-green">Hiring: {d.company.hiring_signal}</div>}
                    {d.company.why_work_here && <div className="mt-2 text-[12.5px] text-ink-3"><span className="font-medium text-ink-2">Why you might want to work here: </span>{d.company.why_work_here}</div>}
                  </div>
                </div>
                {!!d.colleagues.length && (
                  <div><SectionTitle>Also at {d.company.name}</SectionTitle>
                    <div className="flex flex-wrap gap-2">{d.colleagues.map((c) => <Chip key={c.id}>{c.name} · {c.role}</Chip>)}</div></div>
                )}
              </>
            )}
            {tab === "facts" && (
              <>
                {(d.facts.education?.length ?? 0) > 0 && <div><SectionTitle>Education</SectionTitle>{d.facts.education.map((f) => <FactRow key={f.id} icon={<GraduationCap size={14} />} fact={f} />)}</div>}
                {(d.facts.past_company?.length ?? 0) > 0 && <div><SectionTitle>Experience</SectionTitle>{d.facts.past_company.map((f) => <FactRow key={f.id} icon={<Briefcase size={14} />} fact={f} />)}</div>}
                {["location", "hometown", "interest", "role"].filter((k) => d.facts[k]?.length).map((k) => (
                  <div key={k}><SectionTitle>{k}</SectionTitle>{d.facts[k].map((f) => <FactRow key={f.id} icon={<MapPin size={14} />} fact={f} />)}</div>
                ))}
                <div><SectionTitle>Company facts</SectionTitle>{d.company_facts.map((f) => <FactRow key={f.id} icon={<Briefcase size={14} />} fact={f} />)}</div>
                <div><SectionTitle>All sources</SectionTitle>
                  <div className="flex flex-col gap-1">{[...new Set([...d.person.sources, ...d.company.sources])].map((u) => <a key={u} href={u} target="_blank" rel="noreferrer" className="text-[12.5px] text-ink-3 hover:text-ink truncate">{u}</a>)}</div></div>
              </>
            )}
            {tab === "emails" && (
              <div className="space-y-2">
                {!d.emails.length && <div className="text-ink-3">No email candidates yet. Run the <Link className="underline" href="/lab/emails">email finder</Link>.</div>}
                {d.emails.map((e) => (
                  <div key={e.id} className="rounded-lg border border-line px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[13px]">{e.address}</span>
                      {e.is_best && <Chip tone="accent">best</Chip>}
                      <Chip className="ml-auto" tone={EMAIL_META[e.status]?.tone}>{EMAIL_META[e.status]?.label} · {Math.round(e.confidence * 100)}%</Chip>
                    </div>
                    <div className="mt-1 text-[12px] text-ink-4">{e.pattern} · {e.provider} · {e.reason}</div>
                  </div>
                ))}
                <p className="pt-2 text-[12px] text-ink-4">Overlap never emails founders. In self mode every send is rewritten to your own inbox.</p>
              </div>
            )}
            {tab === "activity" && (
              <div className="relative pl-4">
                <div className="absolute left-[5px] top-1 bottom-1 w-px bg-line" />
                {!d.events.length && <div className="text-ink-3">Nothing yet.</div>}
                {d.events.map((e) => (
                  <div key={e.id} className="relative py-2">
                    <span className={`absolute -left-4 top-3.5 size-2.5 rounded-full border-2 border-canvas ${STAGE_META[e.type]?.dot ?? "bg-ink-4"}`} />
                    <div className="text-[13.5px] capitalize">{e.type.replaceAll("_", " ")}</div>
                    <div className="text-[12px] text-ink-4">{new Date(e.at).toLocaleString()}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </Drawer>
  );
}
