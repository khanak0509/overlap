"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Toaster } from "sonner";
import { CommandPalette } from "@/components/shell/command-palette";
import { MobileNav, Sidebar } from "@/components/shell/sidebar";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 5_000, retry: 1, refetchOnWindowFocus: false } },
  }));
  return (
    <QueryClientProvider client={client}>
      <div className="flex min-h-dvh">
        <Sidebar />
        <div className="flex-1 min-w-0">{children}</div>
      </div>
      <MobileNav />
      <CommandPalette />
      <Toaster position="bottom-right" toastOptions={{ className: "!rounded-xl !border-line !shadow-[var(--shadow-pop)] !text-[13.5px]" }} />
    </QueryClientProvider>
  );
}
