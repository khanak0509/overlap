"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Page } from "@/components/shell/page";
import { Button, Card, Textarea } from "@/components/ui";
import { get, send } from "@/lib/api";

const KINDS = [
  { kind: "outreach", title: "First email", hint: "The model follows this structure and tone, but fills it only with real facts." },
  { kind: "follow_up", title: "Follow-up", hint: "Sent when there's no reply after a few days. Short, one new thing, light ask." },
  { kind: "thank_you", title: "Thank you", hint: "After a call. Specific takeaway plus the next step." },
];

function TemplateCard({ kind, title, hint, initial }: { kind: string; title: string; hint: string; initial: string }) {
  const qc = useQueryClient();
  const [body, setBody] = useState(initial);
  useEffect(() => setBody(initial), [initial]);
  const save = useMutation({
    mutationFn: () => send(`/templates/${kind}`, "PUT", { body }),
    onSuccess: () => { toast.success(`${title} template saved`); qc.invalidateQueries({ queryKey: ["templates"] }); },
  });
  return (
    <Card className="p-5">
      <div className="font-medium">{title}</div>
      <div className="text-[12.5px] text-ink-3 mt-0.5 mb-3">{hint}</div>
      <Textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} className="font-mono text-[12.5px] leading-[20px]" />
      <div className="mt-3 flex justify-between items-center">
        <span className="text-[11.5px] text-ink-4">Variables in {"{braces}"} are guidance for the model, not mail-merge.</span>
        <Button size="sm" icon={<Check size={13} />} disabled={body === initial || save.isPending} onClick={() => save.mutate()}>Save</Button>
      </div>
    </Card>
  );
}

export default function TemplatesPage() {
  const templates = useQuery({ queryKey: ["templates"], queryFn: () => get<Record<string, string>>("/templates") });
  return (
    <Page crumbs={[{ label: "Outreach" }, { label: "Templates" }]}>
      <div className="max-w-[760px] mx-auto px-5 md:px-8 py-8 space-y-4">
        {KINDS.map((k) => <TemplateCard key={k.kind} {...k} initial={templates.data?.[k.kind] ?? ""} />)}
      </div>
    </Page>
  );
}
