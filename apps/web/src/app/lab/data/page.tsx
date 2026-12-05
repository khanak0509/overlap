"use client";

import { useQuery } from "@tanstack/react-query";
import { Page } from "@/components/shell/page";
import { Bar, Card, Chip, SectionTitle, Skeleton, Stat } from "@/components/ui";
import { get } from "@/lib/api";

type Data = {
  companies: number; people: number; facts: number; coverage: Record<string, number>; with_public_email: number;
  with_github: number; hiring: number; sectors: [string, number][]; stages: [string, number][]; cities: [string, number][];
  top_sources: [string, number][];
  build: { urls_checked?: number; url_status?: Record<string, number>; problems?: string[]; dropped?: string[] };
};

function Dist({ title, rows }: { title: string; rows: [string, number][] }) {
  const max = Math.max(1, ...rows.map(([, n]) => n));
  return (
    <Card className="p-5">
      <SectionTitle>{title}</SectionTitle>
      <div className="space-y-2">{rows.map(([k, n]) => (
        <div key={k} className="grid grid-cols-[minmax(0,140px)_1fr_28px] gap-3 items-center text-[12.5px]">
          <span className="truncate text-ink-2" title={k}>{k || "unknown"}</span><Bar value={n / max} /><span className="text-right tabular-nums text-ink-3">{n}</span>
        </div>))}</div>
    </Card>
  );
}

export default function DataPage() {
  const d = useQuery({ queryKey: ["lab-data"], queryFn: () => get<Data>("/lab/data") });
  if (!d.data) return <Page crumbs={[{ label: "Lab" }, { label: "Database" }]}><div className="p-8"><Skeleton className="h-64" /></div></Page>;
  const x = d.data;
  return (
    <Page crumbs={[{ label: "Lab" }, { label: "Database" }]}>
      <div className="max-w-[1100px] mx-auto px-5 md:px-8 py-8 space-y-6">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em]">Indian startups I&apos;d want to work at</h1>
          <p className="text-ink-3 mt-1 max-w-2xl">Hand-curated, AI-assisted research from public sources only: company sites, YC pages, press, founders&apos; own sites, GitHub. No LinkedIn scraping. Every fact keeps its source URL.</p>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
          <Stat label="Startups" value={x.companies} /><Stat label="Founders" value={x.people} /><Stat label="Sourced facts" value={x.facts} />
          <Stat label="Hiring now" value={x.hiring} /><Stat label="With GitHub org" value={x.with_github} /><Stat label="Public emails" value={x.with_public_email} />
        </div>
        <Card className="p-5">
          <SectionTitle>Founder field coverage</SectionTitle>
          <div className="grid md:grid-cols-5 gap-4">{Object.entries(x.coverage).map(([k, v]) => (
            <div key={k}><div className="flex justify-between text-[12.5px] mb-1"><span className="text-ink-2">{k.replace("_", " ")}</span><span className="tabular-nums">{Math.round(v * 100)}%</span></div><Bar value={v} /></div>))}</div>
          <p className="mt-3 text-[12px] text-ink-4">Missing means no primary source stated it. We leave it empty rather than guess.</p>
        </Card>
        <div className="grid md:grid-cols-3 gap-4">
          <Dist title="Sectors" rows={x.sectors} /><Dist title="Stages" rows={x.stages} /><Dist title="Cities" rows={x.cities} />
        </div>
        <div className="grid md:grid-cols-2 gap-4">
          <Dist title="Where facts come from" rows={x.top_sources} />
          <Card className="p-5">
            <SectionTitle>Build report</SectionTitle>
            <div className="text-[12.5px] text-ink-2 space-y-1">
              <div>Source URLs checked: {x.build.urls_checked ?? 0}</div>
              {x.build.url_status && <div className="flex flex-wrap gap-1">{Object.entries(x.build.url_status).map(([k, v]) => <Chip key={k} tone={k === "ok" ? "green" : k === "blocked" ? "yellow" : "red"}>{k}: {v}</Chip>)}</div>}
              <div className="pt-2 font-medium">Curation decisions</div>
              <ul className="list-disc pl-4 text-ink-3">{[...(x.build.problems ?? []), ...(x.build.dropped ?? [])].map((p) => <li key={p}>{p}</li>)}</ul>
            </div>
          </Card>
        </div>
      </div>
    </Page>
  );
}
