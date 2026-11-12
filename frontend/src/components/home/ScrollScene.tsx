"use client";

import { useEffect } from "react";

/**
 * Scroll-driven scenery for the home page. Sections inside `[data-scene-root]` declare a
 * scene (`data-scene="dark" | "light" | "mist"`); the section whose top has passed 55% of
 * the viewport sets the scene for the whole page, and the background and text colour
 * cross-fade in CSS. The hero photograph also darkens towards the dark scene as it
 * leaves the screen (`--leave`, 0 to 1).
 *
 * Without JavaScript the page keeps the scene written in the markup, which is readable.
 */
export function ScrollScene() {
  useEffect(() => {
    const root = document.querySelector<HTMLElement>("[data-scene-root]");
    if (!root) return;
    const sections = Array.from(root.querySelectorAll<HTMLElement>("[data-scene]"));
    const hero = root.querySelector<HTMLElement>(".hero");
    let raf = 0;

    const update = () => {
      raf = 0;
      const line = window.innerHeight * 0.55;
      let scene = sections[0]?.dataset.scene ?? "light";
      for (const s of sections) if (s.getBoundingClientRect().top <= line) scene = s.dataset.scene ?? scene;
      if (root.dataset.active !== scene) {
        root.dataset.active = scene;
        // Let the header re-read its tone now that the colour under it has changed
        window.dispatchEvent(new Event("scroll"));
      }
      if (hero) {
        const r = hero.getBoundingClientRect();
        const leave = Math.min(1, Math.max(0, -r.top / Math.max(1, r.height)));
        hero.style.setProperty("--leave", leave.toFixed(3));
      }
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(update);
    };

    update();
    root.classList.add("is-live");
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  return null;
}
