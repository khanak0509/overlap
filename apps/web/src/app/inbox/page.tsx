"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Inbox, Loader2, Reply, Send, Sparkles } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Avatar, Button, Card, Empty, SectionTitle, STAGE_META } from "@/components/ui";
import { get, send, type OutreachEvent } from "@/lib/api";

type Due = { person_id: number; name: string; company: string; days: number; sent_at: string };

export default function InboxPage() {
  const qc = useQueryClient();
  const due = useQuery({ queryKey: ["due"], queryFn: () => get<Due[]>("/outreach/due") });
  const events = useQuery({ queryKey: ["events"], queryFn: () => get<OutreachEvent[]>("/outreach/events?limit=60"), refetchInterval: 15_000 });
  const followUp = useMutation({
    mutationFn: (id: number) => send<{ id: number }>(`/outreach/due/${id}/draft`, "POST"),
    onSuccess: (d) => { toast.success("Writing a follow-up", { action: { label: "Open", onClick: () => (window.location.href = `/drafts?open=${d.id}`) } }); qc.invalidateQueries(); },
    onError: (e) => toast.error((e as Error).message),
  });
  const replies = Object.values(
    (events.data ?? []).filter((e) => e.type === "replied").reduce<Record<number, (typeof events.data & object)[number]>>((acc, e) => {
      const prev = acc[e.person_id];
      const auto = (x: typeof e) => !(x.meta as { manual?: boolean } | undefined)?.manual;
      if (!prev || (auto(e) && !auto(prev))) acc[e.person_id] = e;
      return acc;
    }, {}),
  );

  return (
    <Page crumbs={[{ label: "Inbox" }]}>
      <div className="max-w-[880px] mx-auto px-5 md:px-8 py-8 space-y-8">
        <section>
          <SectionTitle>Follow-ups due</SectionTitle>
          {!due.data?.length ? (
            <Card><Empty icon={<Inbox size={18} />} title="Nothing due" body="When someone hasn't replied after a few days, a gentle follow-up shows up here." /></Card>
          ) : (
            <Card className="divide-y divide-line-subtle">
              {due.data.map((d) => (
                <div key={d.person_id} className="flex items-center gap-3 px-4 py-3">
                  <Avatar name={d.name} size={26} />
                  <div className="min-w-0"><div className="font-medium">{d.name} <span className="text-ink-3 font-normal">· {d.company}</span></div>
                    <div className="text-[12.5px] text-ink-4">No reply for {d.days} days</div></div>
                  <Button size="sm" className="ml-auto" icon={followUp.isPending ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                    onClick={() => followUp.mutate(d.person_id)}>Write follow-up</Button>
                </div>
              ))}
            </Card>
          )}
        </section>
        <section>
          <SectionTitle>Replies</SectionTitle>
          <Card className="divide-y divide-line-subtle">
            {!replies.length && <div className="px-4 py-6 text-ink-3 text-[13px]">No replies yet. In self mode, reply to a test email from your other inbox and it appears here within two minutes.</div>}
            {replies.map((e) => (
              <Link key={e.id} href={`/people?open=${e.person_id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-surface">
                <Reply size={15} className="text-green" />
                <div className="min-w-0"><div className="font-medium">{e.person}</div>
                  <div className="text-[12.5px] text-ink-4 truncate">{String(e.meta.subject ?? "")} · {String(e.meta.detected ?? "manual")}</div></div>
                <span className="ml-auto text-[12px] text-ink-4">{new Date(e.at).toLocaleString()}</span>
              </Link>
            ))}
          </Card>
        </section>
        <section>
          <SectionTitle>Recent activity</SectionTitle>
          <Card className="divide-y divide-line-subtle">
            {(events.data ?? []).slice(0, 25).map((e) => (
              <div key={e.id} className="flex items-center gap-3 px-4 h-10 text-[13px]">
                <span className={`size-2 rounded-full ${STAGE_META[e.type]?.dot ?? "bg-ink-4"}`} />
                <span className="text-ink-2"><span className="font-medium text-ink">{e.person}</span> · {e.type.replaceAll("_", " ")}</span>
                {e.type === "sent" && <Send size={12} className="text-ink-4" />}
                <span className="ml-auto text-[12px] text-ink-4">{new Date(e.at).toLocaleString()}</span>
              </div>
            ))}
          </Card>
        </section>
      </div>
    </Page>
  );
}
