"use client";

import { useEffect } from "react";

import { usePathname } from "@/i18n/navigation";

/**
 * Reads what is under the header (via hit-testing, so it works for any layout) and sets
 * data-tone="dark" when that is a photo or a red/slate panel, so the bar can go transparent
 * with light text there and paper-coloured elsewhere. Renders nothing.
 */
export function HeaderTone() {
  const pathname = usePathname();

  useEffect(() => {
    const header = document.querySelector<HTMLElement>("[data-header]");
    if (!header) return;
    let frame = 0;

    const update = () => {
      frame = 0;
      const probeY = header.offsetHeight / 2;
      const under = document
        .elementsFromPoint(window.innerWidth / 2, probeY)
        .find((el) => !header.contains(el));
      const panel = under?.closest<HTMLElement>("[data-tone]");
      // On the home page's scenes the bar follows the scene colour (see ScrollScene)
      const scene = panel ? null : under?.closest<HTMLElement>("[data-scene-root]");
      const tone = panel?.dataset.tone ?? (scene?.dataset.active === "dark" ? "dark" : "light");
      header.dataset.tone = tone === "dark" ? "dark" : "light";
      header.dataset.scrolled = window.scrollY > 8 ? "true" : "false";
    };
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };

    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    // The intro overlay finishing changes what is under the bar without a scroll.
    document.addEventListener("animationend", schedule, true);
    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      document.removeEventListener("animationend", schedule, true);
    };
  }, [pathname]);

  return null;
}
