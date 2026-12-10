"use client";

import { useEffect } from "react";

/**
 * Fades [data-rise] elements up as they scroll into view (opacity and 12px, staggered by --i).
 * Content is only hidden after this runs, and elements already on screen are left alone, so the
 * first paint and LCP never wait for it. Reduced motion: nothing moves.
 */
export function RiseOnScroll() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const root = document.documentElement;
    const els = Array.from(document.querySelectorAll<HTMLElement>("[data-rise]"));
    const fold = window.innerHeight * 0.92;
    const later = els.filter((el) => {
      const below = el.getBoundingClientRect().top > fold;
      if (!below) el.setAttribute("data-in", "");
      return below;
    });
    root.classList.add("js-rise");
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.setAttribute("data-in", "");
          io.unobserve(e.target);
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    later.forEach((el) => io.observe(el));
    return () => {
      io.disconnect();
      root.classList.remove("js-rise");
    };
  }, []);
  return null;
}
