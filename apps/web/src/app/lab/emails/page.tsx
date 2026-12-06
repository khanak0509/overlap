"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Loader2, MailSearch } from "lucide-react";
import { Fragment, useState } from "react";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Button, Card, Chip, EMAIL_META, Empty, SectionTitle, Stat } from "@/components/ui";
import { get, send, type EmailCandidate } from "@/lib/api";

type Row = { person_id: number; name: string; company: string; domain: string; best: EmailCandidate | null; candidates: EmailCandidate[] };
type Summary = { ran_at?: string; people?: number; domains?: number; domains_with_mx?: number; providers?: Record<string, number>; statuses?: Record<string, number>; probe_enabled?: boolean; catch_all_rate?: number | null; avg_confidence?: number };

const LADDER = [
  ["1. Candidates", "Name split (honorifics, initials, multi-part Indian names) → 6-10 patterns ranked by prior."],
  ["2. Evidence", "Addresses the person or company published on their own site teach the domain's pattern."],
  ["3. DNS MX", "No MX record means mail can't be delivered. Provider (Google, Microsoft, Zoho) changes how checks behave."],
  ["4. SMTP RCPT (optional)", "Ask the server whether the mailbox exists, after testing a random address to detect catch-alls. Needs port 25, so off by default."],
  ["5. Verdict", "valid / risky (catch-all) / unknown / invalid, with a confidence score and a reason."],
];

export default function EmailsPage() {
  const qc = useQueryClient();
  const [open, setOpen] = useState<number | null>(null);
  const data = useQuery({ queryKey: ["lab-emails"], queryFn: () => get<{ summary: Summary; rows: Row[] }>("/lab/emails"), refetchInterval: 5000 });
  const run = useMutation({
    mutationFn: () => send<{ queued: number }>("/lab/emails/run", "POST", { limit: 500 }),
    onSuccess: (r) => { toast.success(`Checking ${r.queued} founders`, { description: "DNS lookups take a few seconds." }); setTimeout(() => qc.invalidateQueries(), 4000); },
    onError: (e) => toast.error((e as Error).message),
  });
  const s = data.data?.summary ?? {};
  const rows = data.data?.rows ?? [];
  return (
    <Page crumbs={[{ label: "Lab" }, { label: "Email finder" }]}
      actions={<Button variant="primary" icon={run.isPending ? <Loader2 size={14} className="animate-spin" /> : <MailSearch size={14} />} onClick={() => run.mutate()}>Re-check all founders</Button>}>
      <div className="max-w-[1100px] mx-auto px-5 md:px-8 py-8 space-y-6">
        <div className="grid md:grid-cols-[minmax(0,1fr)_380px] gap-6">
          <div>
            <h1 className="text-[22px] font-semibold tracking-[-0.02em]">Finding founder emails, honestly</h1>
            <p className="text-ink-3 mt-1">A free, open pipeline that shows its confidence instead of pretending. Overlap never sends to these addresses. They only feed the confidence badge and the cost model.</p>
            <div className="mt-4 space-y-2">{LADDER.map(([t, b]) => (
              <div key={t} className="flex gap-3 text-[13px]"><span className="font-medium w-44 shrink-0">{t}</span><span className="text-ink-3">{b}</span></div>))}</div>
          </div>
          <div className="grid grid-cols-2 gap-2 content-start">
            <Stat label="Founders checked" value={s.people ?? 0} /><Stat label="Domains with MX" value={`${s.domains_with_mx ?? 0}/${s.domains ?? 0}`} />
            <Stat label="Avg confidence" value={`${Math.round((s.avg_confidence ?? 0) * 100)}%`} />
            <Stat label="Catch-all rate" value={s.catch_all_rate === null || s.catch_all_rate === undefined ? "n/a" : `${Math.round(s.catch_all_rate * 100)}%`} sub={s.probe_enabled ? undefined : "needs SMTP probe"} />
          </div>
        </div>
        {s.providers && (
          <Card className="p-4 flex flex-wrap gap-2 items-center">
            <span className="text-[12.5px] text-ink-3 mr-2">Mail providers</span>
            {Object.entries(s.providers).map(([k, v]) => <Chip key={k}>{k}: {v}</Chip>)}
            <span className="text-[12.5px] text-ink-3 ml-4 mr-2">Statuses</span>
            {Object.entries(s.statuses ?? {}).map(([k, v]) => <Chip key={k} tone={EMAIL_META[k]?.tone}>{EMAIL_META[k]?.label ?? k}: {v}</Chip>)}
          </Card>
        )}
        <Card className="overflow-hidden">
          <div className="px-4 py-2.5 border-b border-line-subtle"><SectionTitle>Results</SectionTitle></div>
          {!rows.length ? <Empty icon={<MailSearch size={18} />} title="Not run yet" body="Run it on a sample of founders to see the pipeline work." /> : (
            <table className="w-full text-[13px]">
              <tbody>
                {rows.map((r) => (
                  <Fragment key={r.person_id}>
                    <tr className="border-b border-line-subtle hover:bg-surface cursor-pointer" onClick={() => setOpen(open === r.person_id ? null : r.person_id)}>
                      <td className="px-4 h-10 font-medium">{r.name}</td>
                      <td className="px-3 text-ink-3">{r.company}</td>
                      <td className="px-3 font-mono text-[12.5px]">{r.best?.address}</td>
                      <td className="px-3">{r.best && <Chip tone={EMAIL_META[r.best.status]?.tone}>{EMAIL_META[r.best.status]?.label} · {Math.round(r.best.confidence * 100)}%</Chip>}</td>
                      <td className="px-3 text-ink-4 text-[12px]">{r.best?.provider}</td>
                      <td className="px-3"><ChevronDown size={14} className={`text-ink-4 transition-transform ${open === r.person_id ? "rotate-180" : ""}`} /></td>
                    </tr>
                    {open === r.person_id && (
                      <tr><td colSpan={6} className="bg-surface px-4 py-3">
                        {r.candidates.map((c) => (
                          <div key={c.id} className="flex gap-3 text-[12.5px] py-1">
                            <span className="font-mono w-64 truncate">{c.address}</span><span className="text-ink-3 w-24">{c.pattern}</span>
                            <span className="text-ink-3 w-16 tabular-nums">{Math.round(c.confidence * 100)}%</span><span className="text-ink-4 truncate">{c.reason}</span>
                          </div>))}
                      </td></tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </Page>
  );
}
