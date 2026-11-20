"use client";

import { useEffect } from "react";

const TARGETS = ".card, .night-card, .day-card, .glass, .c-btn, .c-cta, .join-card, .person-card, .employment-actions a, .header-cta, .job-card, .help-card, .rp__seat, .expr__card";

/**
 * Tells cards and buttons where the pointer is (`--mx`, `--my` in px), so CSS can light
 * them from that spot on hover. One passive listener for the whole page; touch input and
 * reduced-motion visitors are left alone.
 */
export function PointerGlow() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const onMove = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      const el = (e.target as Element | null)?.closest?.<HTMLElement>(TARGETS);
      if (!el) return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${e.clientX - r.left}px`);
      el.style.setProperty("--my", `${e.clientY - r.top}px`);
    };
    document.addEventListener("pointermove", onMove, { passive: true });
    return () => document.removeEventListener("pointermove", onMove);
  }, []);

  return null;
}
