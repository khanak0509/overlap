"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, GitBranch, Search } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Page } from "@/components/shell/page";
import { Avatar, Chip, Input, Skeleton } from "@/components/ui";
import { get, type CompanyCard } from "@/lib/api";

type Company = CompanyCard & {
  description: string; why_work_here: string; rubric: Record<string, number>; sources: string[];
  founders: { id: number; name: string; role: string; stage: string }[];
};

export default function CompaniesPage() {
  const companies = useQuery({ queryKey: ["companies"], queryFn: () => get<Company[]>("/companies") });
  const [q, setQ] = useState("");
  const rows = useMemo(() => (companies.data ?? []).filter((c) =>
    `${c.name} ${c.sector} ${c.tags.join(" ")} ${c.city}`.toLowerCase().includes(q.toLowerCase())), [companies.data, q]);
  return (
    <Page crumbs={[{ label: "Companies" }, { label: `${companies.data?.length ?? ""} Indian startups` }]}>
      <div className="px-4 md:px-5 py-2.5 border-b border-line-subtle flex items-center gap-2">
        <div className="relative w-full sm:w-72"><Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-4" />
          <Input className="pl-8" placeholder="Search name, sector, tag, city…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <span className="ml-auto text-[12.5px] text-ink-4">Every company is sourced. Hover the sources count to check.</span>
      </div>
      {companies.isLoading ? <div className="p-5 space-y-2">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1000px] text-[13.5px] border-separate border-spacing-0">
            <thead className="sticky top-0 bg-canvas z-10"><tr className="text-left text-[12px] text-ink-3">
              {["Company", "Sector", "Stage", "City", "Founders", "Why work here", "Sources"].map((h) => <th key={h} className="font-medium h-9 px-3 border-b border-line">{h}</th>)}
            </tr></thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id} className="hover:bg-surface align-top">
                  <td className="px-3 py-2.5 border-b border-line-subtle">
                    <div className="flex items-center gap-2 font-medium"><Avatar name={c.name} size={20} square />{c.name}
                      {c.yc_batch && <Chip tone="accent" className="h-[18px] text-[11px]">YC {c.yc_batch}</Chip>}</div>
                    <div className="flex items-center gap-2 mt-1 text-[12px] text-ink-4">
                      {c.website && <a href={c.website} target="_blank" rel="noreferrer" className="hover:text-ink-2 flex items-center gap-0.5">{c.domain}<ArrowUpRight size={11} /></a>}
                      {c.github_org && <a href={`https://github.com/${c.github_org}`} target="_blank" rel="noreferrer" className="hover:text-ink-2 flex items-center gap-0.5"><GitBranch size={11} />{c.github_org}</a>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 border-b border-line-subtle text-ink-2">{c.sector}<div className="flex flex-wrap gap-1 mt-1">{c.tags.slice(0, 3).map((t) => <Chip key={t} className="h-[18px] text-[11px]">{t}</Chip>)}</div></td>
                  <td className="px-3 py-2.5 border-b border-line-subtle text-ink-2">{c.stage}{c.founded_year && <div className="text-[12px] text-ink-4">est. {c.founded_year}</div>}</td>
                  <td className="px-3 py-2.5 border-b border-line-subtle text-ink-2">{c.city || "-"}</td>
                  <td className="px-3 py-2.5 border-b border-line-subtle">
                    {c.founders.map((f) => <Link key={f.id} href={`/people?open=${f.id}`} className="block text-ink-2 hover:text-ink hover:underline underline-offset-2">{f.name}</Link>)}
                  </td>
                  <td className="px-3 py-2.5 border-b border-line-subtle text-ink-3 text-[12.5px] max-w-[320px]">{c.why_work_here}</td>
                  <td className="px-3 py-2.5 border-b border-line-subtle"><span title={c.sources.join("\n")} className="text-ink-3 underline decoration-dotted underline-offset-2 cursor-help">{c.sources.length}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}
