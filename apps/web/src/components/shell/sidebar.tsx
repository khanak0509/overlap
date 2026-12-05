"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, Bot, Building2, Database, FileText, Home, Inbox, KanbanSquare, MailCheck, PanelLeftClose,
  PanelLeftOpen, PenLine, Search, Settings, UserRound, Users,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { DEMO, get, type DraftRow, type Health } from "@/lib/api";
import { Kbd, cn } from "@/components/ui";
import { openPalette } from "./command-palette";

type Item = { href: string; label: string; icon: ReactNode; badge?: number };

export function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
      <circle cx="9" cy="12" r="6.5" fill="none" stroke="#1c1d1f" strokeWidth="2.2" />
      <circle cx="15" cy="12" r="6.5" fill="none" stroke="#e8890c" strokeWidth="2.2" />
      <path d="M12 6.8a6.5 6.5 0 0 1 0 10.4a6.5 6.5 0 0 1 0-10.4z" fill="#e8890c" opacity="0.9" />
    </svg>
  );
}

function NavItem({ item, collapsed, active }: { item: Item; collapsed: boolean; active: boolean }) {
  return (
    <Link
      href={item.href}
      title={collapsed ? item.label : undefined}
      className={cn(
        "group flex items-center gap-2 h-[30px] rounded-lg px-2 text-[13.5px] font-medium transition-colors",
        active ? "bg-canvas text-ink border border-line shadow-xs" : "text-ink-2 border border-transparent hover:bg-surface-2 hover:text-ink",
        collapsed && "justify-center px-0",
      )}
    >
      <span className={cn("shrink-0", active ? "text-ink" : "text-ink-3 group-hover:text-ink-2")}>{item.icon}</span>
      {!collapsed && <span className="truncate">{item.label}</span>}
      {!collapsed && !!item.badge && (
        <span className="ml-auto h-[18px] min-w-[18px] px-1 grid place-items-center rounded-full bg-accent-soft text-[11px] text-[#9a5800] font-semibold">{item.badge}</span>
      )}
    </Link>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health"), refetchInterval: 30_000 });
  const review = useQuery({ queryKey: ["drafts", "review"], queryFn: () => get<DraftRow[]>("/drafts?status=review"), refetchInterval: 8_000 });
  const due = useQuery({ queryKey: ["due"], queryFn: () => get<unknown[]>("/outreach/due"), refetchInterval: 60_000 });

  const sections: { title?: string; items: Item[] }[] = [
    { items: [
      { href: "/", label: "Home", icon: <Home size={16} /> },
      { href: "/inbox", label: "Inbox", icon: <Inbox size={16} />, badge: due.data?.length },
      { href: "/onboarding", label: "Your background", icon: <UserRound size={16} /> },
    ] },
    { title: "Records", items: [
      { href: "/people", label: "People", icon: <Users size={16} /> },
      { href: "/companies", label: "Companies", icon: <Building2 size={16} /> },
    ] },
    { title: "Outreach", items: [
      { href: "/drafts", label: "Review & send", icon: <PenLine size={16} />, badge: review.data?.length },
      { href: "/board", label: "Pipeline", icon: <KanbanSquare size={16} /> },
      { href: "/templates", label: "Templates", icon: <FileText size={16} /> },
      { href: "/analytics", label: "Analytics", icon: <BarChart3 size={16} /> },
    ] },
    { title: "Lab", items: [
      { href: "/runs", label: "Agent runs", icon: <Bot size={16} /> },
      { href: "/lab/data", label: "Database", icon: <Database size={16} /> },
      { href: "/lab/emails", label: "Email finder", icon: <MailCheck size={16} /> },
      { href: "/settings", label: "Settings", icon: <Settings size={16} /> },
    ] },
  ];

  const gen = health.data?.models.gen ?? "qwen3:8b";
  const ready = health.data?.ollama.reachable && health.data?.ollama.required[gen];

  return (
    <aside className={cn("hidden md:flex flex-col shrink-0 border-r border-line bg-surface h-dvh sticky top-0 transition-[width] duration-200", collapsed ? "w-[60px]" : "w-[240px]")}>
      <div className={cn("flex items-center gap-2 h-12 px-3", collapsed && "justify-center px-0")}>
        <Logo />
        {!collapsed && <span className="text-[15px] font-semibold tracking-[-0.02em]">Overlap</span>}
        {!collapsed && (
          <button onClick={() => setCollapsed(true)} className="ml-auto grid place-items-center size-7 rounded-md text-ink-3 hover:bg-surface-2" aria-label="Collapse sidebar">
            <PanelLeftClose size={15} />
          </button>
        )}
      </div>
      <div className="px-2">
        {collapsed ? (
          <button onClick={() => setCollapsed(false)} className="w-full grid place-items-center h-8 rounded-lg text-ink-3 hover:bg-surface-2" aria-label="Expand sidebar">
            <PanelLeftOpen size={15} />
          </button>
        ) : (
          <button onClick={openPalette} className="w-full flex items-center gap-2 h-8 px-2 rounded-lg border border-line bg-canvas text-ink-3 text-[13px] shadow-xs hover:border-[#d5d9df] transition-colors">
            <Search size={14} /> Quick actions <span className="ml-auto flex gap-0.5"><Kbd>⌘</Kbd><Kbd>K</Kbd></span>
          </button>
        )}
      </div>
      <nav className="flex-1 overflow-y-auto scrollbar-thin px-2 py-2 space-y-4">
        {sections.map((section, i) => (
          <div key={i} className="space-y-0.5">
            {section.title && !collapsed && <div className="px-2 pb-1 text-[11.5px] font-medium text-ink-4">{section.title}</div>}
            {section.items.map((item) => (
              <NavItem key={item.href} item={item} collapsed={collapsed}
                active={item.href === "/" ? pathname === "/" : pathname.startsWith(item.href)} />
            ))}
          </div>
        ))}
      </nav>
      {!collapsed && (
        <div className="m-2 rounded-lg border border-line bg-canvas px-2.5 py-2 text-[12px] leading-4">
          <div className="flex items-center gap-1.5 font-medium text-ink-2">
            <span className={cn("size-1.5 rounded-full", DEMO ? "bg-blue" : ready ? "bg-[#10b981]" : "bg-[#f59e0b]")} />
            {DEMO ? "Read-only demo" : ready ? `Running locally · ${gen}` : health.isLoading ? "Checking models…" : "Models not ready"}
          </div>
          <div className="mt-0.5 text-ink-4">{DEMO ? "Recorded from a real local run" : "Your CV never leaves this Mac."}</div>
        </div>
      )}
    </aside>
  );
}

export function MobileNav() {
  const pathname = usePathname();
  const items = [
    { href: "/", icon: <Home size={18} />, label: "Home" },
    { href: "/people", icon: <Users size={18} />, label: "People" },
    { href: "/drafts", icon: <PenLine size={18} />, label: "Review" },
    { href: "/board", icon: <KanbanSquare size={18} />, label: "Pipeline" },
    { href: "/runs", icon: <Bot size={18} />, label: "Runs" },
  ];
  return (
    <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-line bg-canvas/95 backdrop-blur grid grid-cols-5 h-14">
      {items.map((it) => (
        <Link key={it.href} href={it.href} className={cn("flex flex-col items-center justify-center gap-0.5 text-[11px]",
          (it.href === "/" ? pathname === "/" : pathname.startsWith(it.href)) ? "text-ink" : "text-ink-4")}>
          {it.icon}{it.label}
        </Link>
      ))}
    </nav>
  );
}
