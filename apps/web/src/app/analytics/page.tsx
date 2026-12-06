"use client";

import { useQuery } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Page } from "@/components/shell/page";
import { Bar, Card, SectionTitle, Skeleton, STAGE_META, Stat } from "@/components/ui";
import { get } from "@/lib/api";

type Analytics = {
  tiles: { drafted: number; sent: number; replied: number; reply_rate: number; median_reply_hours: number | null; meetings: number; follow_ups_due: number };
  series: { date: string; sent: number; replied: number; drafted: number }[];
  stages: Record<string, number>;
};

function formatHours(h: number | null) {
  if (h === null) return "-";
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`;
  if (h < 48) return `${Math.round(h * 10) / 10}h`;
  return `${Math.round(h / 24)}d`;
}

export default function AnalyticsPage() {
  const a = useQuery({ queryKey: ["analytics"], queryFn: () => get<Analytics>("/outreach/analytics") });
  const t = a.data?.tiles;
  const funnelMax = Math.max(1, ...Object.values(a.data?.stages ?? {}));
  return (
    <Page crumbs={[{ label: "Outreach" }, { label: "Analytics" }]}>
      <div className="max-w-[1100px] mx-auto px-5 md:px-8 py-8 space-y-6">
        {!t ? <Skeleton className="h-24" /> : (
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
            <Stat label="Drafted" value={t.drafted} /><Stat label="Sent" value={t.sent} />
            <Stat label="Replied" value={t.replied} tone={t.replied ? "green" : undefined} />
            <Stat label="Reply rate" value={`${Math.round(t.reply_rate * 100)}%`} />
            <Stat label="Median reply time" value={formatHours(t.median_reply_hours)} />
            <Stat label="Meetings" value={t.meetings} />
          </div>
        )}
        <div className="grid lg:grid-cols-[minmax(0,1fr)_320px] gap-6">
          <Card className="p-5">
            <SectionTitle>Activity over time</SectionTitle>
            <div className="h-[260px]">
              <ResponsiveContainer>
                <AreaChart data={a.data?.series ?? []} margin={{ left: -20, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="sent" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3b82f6" stopOpacity={0.18} /><stop offset="100%" stopColor="#3b82f6" stopOpacity={0} /></linearGradient>
                    <linearGradient id="rep" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10b981" stopOpacity={0.2} /><stop offset="100%" stopColor="#10b981" stopOpacity={0} /></linearGradient>
                  </defs>
                  <CartesianGrid stroke="#eeeff1" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#8f99a8" }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#8f99a8" }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid #e4e7ec", fontSize: 12 }} />
                  <Area type="monotone" dataKey="drafted" stroke="#e8890c" fill="transparent" strokeDasharray="4 3" />
                  <Area type="monotone" dataKey="sent" stroke="#3b82f6" fill="url(#sent)" strokeWidth={1.6} />
                  <Area type="monotone" dataKey="replied" stroke="#10b981" fill="url(#rep)" strokeWidth={1.6} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-5">
            <SectionTitle>Pipeline</SectionTitle>
            <div className="space-y-3">
              {Object.entries(a.data?.stages ?? {}).map(([k, v]) => (
                <div key={k}><div className="flex justify-between text-[12.5px] mb-1"><span className="text-ink-2">{STAGE_META[k]?.label}</span><span className="tabular-nums text-ink-3">{v}</span></div>
                  <Bar value={v / funnelMax} className={STAGE_META[k]?.dot} /></div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </Page>
  );
}
