"use client";

import { motion } from "motion/react";
import { Avatar, Chip, REASON_TONE } from "@/components/ui";
import type { Reason } from "@/lib/api";

const RINGS = [70, 112];

export function OverlapOrbit({ you, them, reasons }: { you: string; them: string; reasons: Reason[] }) {
  const chips = reasons.slice(0, 6);
  const size = 280;
  const c = size / 2;
  return (
    <div className="relative mx-auto" style={{ width: size, height: size }}>
      {RINGS.map((r) => (
        <div key={r} className="absolute rounded-full border border-line" style={{ width: r * 2, height: r * 2, left: c - r, top: c - r }} />
      ))}
      <motion.div className="absolute grid place-items-center rounded-full bg-canvas border border-line shadow-[var(--shadow-pop)]"
        style={{ width: 84, height: 84, left: c - 42, top: c - 42 }}
        initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}>
        <div className="flex -space-x-2">
          <Avatar name={you || "You"} size={30} />
          <Avatar name={them} size={30} />
        </div>
      </motion.div>
      {chips.map((r, i) => {
        const angle = (-90 + (360 / Math.max(chips.length, 1)) * i) * (Math.PI / 180);
        const radius = RINGS[i % 2];
        const x = c + radius * Math.cos(angle);
        const y = c + radius * Math.sin(angle);
        return (
          <motion.div key={i} className="absolute -translate-x-1/2 -translate-y-1/2"
            style={{ left: x, top: y }}
            initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.08 * i + 0.1 }}>
            <Chip tone={REASON_TONE[r.kind] ?? "neutral"} className="shadow-xs">{r.label}</Chip>
          </motion.div>
        );
      })}
      {!chips.length && (
        <div className="absolute inset-x-0 bottom-3 text-center text-[12px] text-ink-4">No shared background found. The email will lean on their work.</div>
      )}
    </div>
  );
}
