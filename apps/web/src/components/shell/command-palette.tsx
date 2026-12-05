"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Command } from "cmdk";
import { AnimatePresence, motion } from "motion/react";
import { Bot, Building2, Database, KanbanSquare, MailCheck, PenLine, Sparkles, UserRound, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { get, send, type PersonRow } from "@/lib/api";
import { Avatar } from "@/components/ui";

const OPEN_EVENT = "overlap:palette";
export const openPalette = () => window.dispatchEvent(new Event(OPEN_EVENT));

function Item({ children, onSelect, icon, hint }: { children: ReactNode; onSelect: () => void; icon?: ReactNode; hint?: ReactNode }) {
  return (
    <Command.Item onSelect={onSelect}
      className="flex items-center gap-2.5 h-9 px-2.5 rounded-lg text-[13.5px] text-ink-2 cursor-pointer data-[selected=true]:bg-surface-2 data-[selected=true]:text-ink">
      <span className="text-ink-3">{icon}</span>
      <span className="truncate">{children}</span>
      {hint && <span className="ml-auto text-[12px] text-ink-4 truncate">{hint}</span>}
    </Command.Item>
  );
}

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const qc = useQueryClient();
  const people = useQuery({ queryKey: ["people"], queryFn: () => get<{ people: PersonRow[] }>("/people"), enabled: open });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, onOpen);
    };
  }, []);

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  const draftTop = async (n: number) => {
    setOpen(false);
    const ids = (people.data?.people ?? []).filter((p) => p.stage === "new").slice(0, n).map((p) => p.id);
    if (!ids.length) return toast("No uncontacted people left to draft for.");
    try {
      const res = await send<{ created: number[] }>("/drafts/batch", "POST", { person_ids: ids });
      toast.success(`Drafting ${res.created.length} emails`, { description: "Watch them in Agent runs or Review & send." });
      qc.invalidateQueries();
      router.push("/drafts");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[60] bg-[#101828]/15 grid place-items-start justify-center pt-[12vh] px-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)}>
          <motion.div initial={{ y: -8, scale: 0.98, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: -8, opacity: 0 }}
            transition={{ duration: 0.16, ease: [0.2, 0, 0, 1] }} onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[620px] rounded-xl border border-line bg-canvas shadow-[var(--shadow-pop)] overflow-hidden">
            <Command label="Quick actions" loop>
              <Command.Input autoFocus placeholder="Search people, companies or actions…"
                className="w-full h-12 px-4 border-b border-line-subtle outline-none text-[15px] placeholder:text-placeholder" />
              <Command.List className="max-h-[360px] overflow-y-auto scrollbar-thin p-1.5">
                <Command.Empty className="py-8 text-center text-ink-3">No results.</Command.Empty>
                <Command.Group heading="Actions" className="[&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11.5px] [&_[cmdk-group-heading]]:text-ink-4">
                  <Item icon={<Sparkles size={15} />} onSelect={() => draftTop(5)} hint="best matches you haven't contacted">Draft emails for top 5</Item>
                  <Item icon={<Sparkles size={15} />} onSelect={() => draftTop(10)}>Draft emails for top 10</Item>
                  <Item icon={<UserRound size={15} />} onSelect={() => go("/onboarding")}>Update your background</Item>
                  <Item icon={<MailCheck size={15} />} onSelect={() => go("/lab/emails")}>Run the email finder</Item>
                </Command.Group>
                <Command.Group heading="Go to" className="[&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11.5px] [&_[cmdk-group-heading]]:text-ink-4">
                  <Item icon={<Users size={15} />} onSelect={() => go("/people")}>People</Item>
                  <Item icon={<Building2 size={15} />} onSelect={() => go("/companies")}>Companies</Item>
                  <Item icon={<PenLine size={15} />} onSelect={() => go("/drafts")}>Review & send</Item>
                  <Item icon={<KanbanSquare size={15} />} onSelect={() => go("/board")}>Pipeline</Item>
                  <Item icon={<Bot size={15} />} onSelect={() => go("/runs")}>Agent runs</Item>
                  <Item icon={<Database size={15} />} onSelect={() => go("/lab/data")}>Database</Item>
                </Command.Group>
                {!!people.data?.people.length && (
                  <Command.Group heading="People" className="[&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11.5px] [&_[cmdk-group-heading]]:text-ink-4">
                    {people.data.people.map((p) => (
                      <Item key={p.id} icon={<Avatar name={p.name} size={18} />} onSelect={() => go(`/people?open=${p.id}`)}
                        hint={`${p.role} · ${p.company.name}`}>
                        {p.name}
                        <span className="sr-only">{p.company.name}</span>
                      </Item>
                    ))}
                  </Command.Group>
                )}
              </Command.List>
            </Command>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
