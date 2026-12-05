"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Circle, Sparkles } from "lucide-react";
import Link from "next/link";
import { Page } from "@/components/shell/page";
import { Avatar, Button, Card, Chip, REASON_TONE, SectionTitle, Skeleton, Stat, cn } from "@/components/ui";
import { get, type DraftRow, type Health, type PersonRow, type ProfilePayload } from "@/lib/api";

type Analytics = { tiles: { drafted: number; sent: number; replied: number; reply_rate: number; median_reply_hours: number | null; meetings: number; follow_ups_due: number } };

export default function Home() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => get<ProfilePayload>("/profile") });
  const people = useQuery({ queryKey: ["people"], queryFn: () => get<{ people: PersonRow[] }>("/people") });
  const stats = useQuery({ queryKey: ["analytics"], queryFn: () => get<Analytics>("/outreach/analytics") });
  const review = useQuery({ queryKey: ["drafts", "review"], queryFn: () => get<DraftRow[]>("/drafts?status=review") });
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health") });

  const factCount = Object.values(profile.data?.facts ?? {}).flat().length;
  const t = stats.data?.tiles;
  const steps = [
    { done: !!health.data?.ollama.required[health.data.models.gen], label: "Local model ready", href: "/settings" },
    { done: factCount > 0, label: "Add your background", href: "/onboarding" },
    { done: (t?.drafted ?? 0) > 0, label: "Draft your first emails", href: "/people" },
    { done: (t?.sent ?? 0) > 0, label: "Review and send a test", href: "/drafts" },
    { done: (t?.replied ?? 0) > 0, label: "Get a reply tracked", href: "/board" },
  ];
  const top = (people.data?.people ?? []).filter((p) => p.stage === "new").slice(0, 6);
  const first = profile.data?.profile.name?.split(" ")[0];

  return (
    <Page crumbs={[{ label: "Home" }]}>
      <div className="max-w-[1100px] mx-auto px-5 md:px-8 py-8 space-y-8">
        <div className="relative overflow-hidden rounded-2xl border border-line px-6 md:px-10 py-10 bg-[linear-gradient(180deg,#ffffff_0%,#f6f5ff_100%)]">
          <div className="text-[13px] text-ink-3 mb-2">{first ? `Hey ${first}` : "Welcome"} 👋</div>
          <h1 className="text-[34px] md:text-[44px] leading-[1.02] font-semibold tracking-[-0.03em] max-w-[640px]">
            Cold email, <span className="text-ink-3">but warm.</span>
          </h1>
          <p className="mt-3 text-[16px] text-ink-3 max-w-[560px]">Overlap finds Indian startup founders you genuinely share something with, writes emails where every line is true, and tracks what happens next. All of it runs on your Mac.</p>
          <div className="mt-6 flex gap-2">
            <Link href={factCount ? "/people" : "/onboarding"}><Button variant="primary" icon={<Sparkles size={14} />}>{factCount ? "See your best matches" : "Add your background"}</Button></Link>
            <Link href="/runs"><Button>How it works</Button></Link>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Stat label="Drafted" value={t?.drafted ?? "-"} />
          <Stat label="Sent" value={t?.sent ?? "-"} />
          <Stat label="Replied" value={t?.replied ?? "-"} tone={(t?.replied ?? 0) > 0 ? "green" : undefined} />
          <Stat label="Reply rate" value={t ? `${Math.round(t.reply_rate * 100)}%` : "-"} />
          <Stat label="Follow-ups due" value={t?.follow_ups_due ?? "-"} />
        </div>

        <div className="grid lg:grid-cols-[minmax(0,1fr)_340px] gap-6">
          <div>
            <SectionTitle action={<Link href="/people" className="text-[12.5px] text-ink-3 hover:text-ink flex items-center gap-1">All people <ArrowRight size={12} /></Link>}>Best matches you haven&apos;t contacted</SectionTitle>
            <Card className="divide-y divide-line-subtle">
              {people.isLoading && Array.from({ length: 5 }).map((_, i) => <div key={i} className="p-3"><Skeleton className="h-8" /></div>)}
              {top.map((p) => (
                <Link key={p.id} href={`/people?open=${p.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-surface">
                  <Avatar name={p.name} size={28} />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium truncate">{p.name} <span className="text-ink-3 font-normal">· {p.company.name}</span></div>
                    <div className="flex gap-1 mt-1">{p.reasons.slice(0, 2).map((r, i) => <Chip key={i} tone={REASON_TONE[r.kind] ?? "neutral"}>{r.label}</Chip>)}</div>
                  </div>
                  <span className="tabular-nums text-ink-3 text-[13px]">{Math.round(p.score)}</span>
                </Link>
              ))}
            </Card>
          </div>
          <div className="space-y-6">
            <div>
              <SectionTitle>Getting started</SectionTitle>
              <Card className="p-2">
                {steps.map((s) => (
                  <Link key={s.label} href={s.href} className="flex items-center gap-2.5 h-9 px-2 rounded-lg hover:bg-surface">
                    {s.done ? <span className="grid place-items-center size-4 rounded-full bg-green text-white"><Check size={10} /></span> : <Circle size={16} className="text-line" />}
                    <span className={cn("text-[13.5px]", s.done ? "text-ink-3 line-through decoration-line" : "text-ink")}>{s.label}</span>
                  </Link>
                ))}
              </Card>
            </div>
            <div>
              <SectionTitle>Waiting for your review</SectionTitle>
              <Card className="p-2">
                {!review.data?.length && <div className="px-2 py-3 text-[13px] text-ink-3">No drafts waiting.</div>}
                {review.data?.slice(0, 5).map((d) => (
                  <Link key={d.id} href={`/drafts?open=${d.id}`} className="flex items-center gap-2 h-10 px-2 rounded-lg hover:bg-surface">
                    <Avatar name={d.person.name} size={20} /><span className="truncate text-[13.5px]">{d.person.name}</span>
                    <span className="ml-auto text-[12px] text-ink-4 truncate max-w-[120px]">{d.company.name}</span>
                  </Link>
                ))}
              </Card>
            </div>
          </div>
        </div>
      </div>
    </Page>
  );
}
