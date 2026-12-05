"use client";

import { ArrowUpRight } from "lucide-react";
import { Fragment, useState } from "react";
import { cn } from "@/components/ui";
import type { Citation, Sentence } from "@/lib/api";

const host = (u: string) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } };

function Cited({ sentence, citations, flagged }: { sentence: Sentence; citations: Record<string, Citation>; flagged?: string }) {
  const [open, setOpen] = useState(false);
  const cites = sentence.fact_ids.map((id) => [id, citations[id]] as const).filter(([, c]) => c);
  if (!cites.length && !flagged) return <>{sentence.text}</>;
  const theirs = cites.some(([, c]) => c.who !== "you");
  return (
    <span className="relative" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <span className={cn("rounded-[3px] decoration-2 underline underline-offset-[5px] cursor-help transition-colors",
        flagged ? "decoration-[#f5a3a3] bg-red-bg/50" : theirs ? "decoration-[#9fd8b8] hover:bg-green-bg/60" : "decoration-[#c9b8f6] hover:bg-purple-bg/60")}>
        {sentence.text}
      </span>
      {open && (
        <span className="absolute left-0 top-full z-30 mt-1.5 block w-[340px] rounded-xl border border-line bg-canvas p-3 shadow-[var(--shadow-pop)] text-[12.5px] leading-[18px] font-normal">
          {flagged && <span className="block mb-2 text-red">Flagged: {flagged}</span>}
          {cites.map(([id, c]) => (
            <span key={id} className="block py-1.5 border-b border-line-subtle last:border-0">
              <span className="flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-ink-4">
                <span className={cn("size-1.5 rounded-full", c.who === "you" ? "bg-[#8b5cf6]" : "bg-[#10b981]")} />
                {c.who === "you" ? "From your profile" : `About them · ${c.kind.replace("_", " ")}`}
              </span>
              <span className="block text-ink mt-0.5">{c.value}{c.detail ? <span className="text-ink-3"> · {c.detail}</span> : null}</span>
              {c.url ? (
                <a href={c.url} target="_blank" rel="noreferrer" className="mt-0.5 inline-flex items-center gap-0.5 text-ink-4 hover:text-ink-2">
                  {host(c.url)}<ArrowUpRight size={11} />{c.retrieved_at && <span className="ml-1">· checked {new Date(c.retrieved_at).toLocaleDateString()}</span>}
                </a>
              ) : <span className="block text-ink-4">{c.source}</span>}
            </span>
          ))}
        </span>
      )}
    </span>
  );
}

export function ReceiptsBody({ body, sentences, citations, unsupported }: {
  body: string; sentences: Sentence[]; citations: Record<string, Citation>; unsupported: { index: number; reason: string }[];
}) {
  const flagged = new Map(unsupported.map((u) => [u.index, u.reason]));
  const paragraphs = body.split("\n\n");
  let cursor = 0;
  return (
    <div className="space-y-4 text-[14.5px] leading-[24px] text-ink">
      {paragraphs.map((para, pi) => {
        const pieces: React.ReactNode[] = [];
        let rest = para;
        while (cursor < sentences.length) {
          const s = sentences[cursor];
          const at = rest.indexOf(s.text.trim());
          if (at === -1) break;
          if (at > 0) pieces.push(rest.slice(0, at));
          pieces.push(<Cited key={cursor} sentence={s} citations={citations} flagged={flagged.get(cursor)} />);
          rest = rest.slice(at + s.text.trim().length);
          cursor += 1;
        }
        pieces.push(rest);
        return <p key={pi} className="whitespace-pre-wrap">{pieces.map((x, i) => <Fragment key={i}>{x}</Fragment>)}</p>;
      })}
    </div>
  );
}
