"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { DEMO } from "@/lib/api";
import { cn } from "@/components/ui";

export function Page({ crumbs, actions, children, tabs, className, full }: {
  crumbs: { label: string; href?: string }[];
  actions?: ReactNode;
  tabs?: ReactNode;
  children: ReactNode;
  className?: string;
  full?: boolean;
}) {
  return (
    <div className="flex flex-col min-h-dvh md:h-dvh md:min-h-0">
      {DEMO && (
        <div className="h-8 shrink-0 grid place-items-center bg-ink text-[12.5px] text-white/90">
          Read-only demo with data recorded from a real local run · Clone the repo to run it with Ollama
        </div>
      )}
      <header className="h-12 shrink-0 flex items-center gap-3 border-b border-line px-4 md:px-5 bg-canvas/95 backdrop-blur sticky top-0 z-20">
        <nav className="flex items-center gap-1 text-[13.5px] min-w-0">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-1 min-w-0">
              {i > 0 && <ChevronRight size={14} className="text-ink-4 shrink-0" />}
              {c.href ? (
                <Link href={c.href} className="text-ink-3 hover:text-ink truncate">{c.label}</Link>
              ) : (
                <span className={cn("truncate", i === crumbs.length - 1 ? "text-ink font-medium" : "text-ink-3")}>{c.label}</span>
              )}
            </span>
          ))}
        </nav>
        {tabs && <div className="hidden lg:flex items-center ml-2">{tabs}</div>}
        <div className="ml-auto flex items-center gap-2">{actions}</div>
      </header>
      <main className={cn("flex-1 min-h-0 pb-16 md:pb-0", full ? "overflow-hidden" : "overflow-y-auto scrollbar-thin", className)}>{children}</main>
    </div>
  );
}
