"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleX, Clock } from "lucide-react";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Button, Card, Chip, SectionTitle } from "@/components/ui";
import { get, send, type Health } from "@/lib/api";

function Row({ ok, label, detail }: { ok: boolean; label: string; detail?: string }) {
  return (
    <div className="flex items-center gap-2.5 py-2 border-b border-line-subtle last:border-0">
      {ok ? <CircleCheck size={15} className="text-green" /> : <CircleX size={15} className="text-red" />}
      <span className="text-[13.5px]">{label}</span>
      {detail && <span className="ml-auto text-[12.5px] text-ink-3 font-mono">{detail}</span>}
    </div>
  );
}

export default function SettingsPage() {
  const qc = useQueryClient();
  const h = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health") });
  const clock = useQuery({ queryKey: ["clock"], queryFn: () => get<{ offset_days: number; today: string }>("/outreach/clock") });
  const setClock = useMutation({
    mutationFn: (offset_days: number) => send("/outreach/clock", "PUT", { offset_days }),
    onSuccess: () => { qc.invalidateQueries(); toast("Clock moved. Follow-ups recalculated."); },
  });
  const d = h.data;
  return (
    <Page crumbs={[{ label: "Lab" }, { label: "Settings" }]}>
      <div className="max-w-[760px] mx-auto px-5 md:px-8 py-8 space-y-6">
        <Card className="p-5">
          <SectionTitle>Local models (Ollama)</SectionTitle>
          {d && <>
            <Row ok={d.ollama.reachable} label="Ollama server" detail={d.ollama.reachable ? "reachable" : "run `ollama serve`"} />
            {Object.entries(d.ollama.required).map(([m, ok]) => <Row key={m} ok={ok} label={m} detail={ok ? "pulled" : `ollama pull ${m}`} />)}
          </>}
        </Card>
        <Card className="p-5">
          <SectionTitle>Sending</SectionTitle>
          {d && <>
            <div className="flex items-center gap-2 mb-2"><span className="text-[13.5px]">Mode</span><Chip tone={d.send_mode === "self" ? "blue" : "neutral"}>{d.send_mode}</Chip></div>
            <p className="text-[12.5px] text-ink-3 mb-3">{d.send_mode === "self"
              ? "Real SMTP, but every recipient is rewritten to your own test inbox. Founders can never be emailed: a unit test enforces it."
              : "Sandbox: mail goes to a local SMTP sink (Mailpit at localhost:8025). Nothing leaves your machine."}</p>
            <Row ok={d.self_email_set} label="Self test inbox configured" />
            <Row ok={d.send_mode === "sandbox" || d.smtp.auth} label="SMTP credentials" detail={d.smtp.host} />
            <Row ok={d.imap} label="Reply detection (IMAP)" />
            <p className="text-[12px] text-ink-4 mt-3">Credentials live only in your local .env and are never committed.</p>
          </>}
        </Card>
        <Card className="p-5">
          <SectionTitle>Demo clock</SectionTitle>
          <p className="text-[12.5px] text-ink-3 mb-3">Follow-ups are due after a few days of silence. Move the clock forward to demo it without waiting.</p>
          <div className="flex items-center gap-2">
            <Clock size={14} className="text-ink-3" /><span className="text-[13px]">Offset: {clock.data?.offset_days ?? 0} days</span>
            <div className="ml-auto flex gap-1.5">{[0, 3, 5, 10].map((n) => <Button key={n} size="sm" variant={clock.data?.offset_days === n ? "primary" : "secondary"} onClick={() => setClock.mutate(n)}>+{n}d</Button>)}</div>
          </div>
        </Card>
      </div>
    </Page>
  );
}
