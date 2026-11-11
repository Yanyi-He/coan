"use client";

import { useEffect, useRef } from "react";

import { ARC_BOTTOM, ARC_TOP, LEAF, MARK_VIEWBOX, PUPIL } from "@/components/brand/Logo";

const SEEN_KEY = "coan:intro";

/**
 * Opening sequence on the home page, about 3 seconds, once per browser session:
 * the observer symbol in the leaf blinks, glances left and right, turns to look back
 * while a black panel slides across, then the black lifts to reveal the page.
 *
 * The motion is pure CSS (home.css). This inline script decides before first paint
 * whether to play it at all: not when it has played this session, not when the visitor
 * prefers reduced motion, and never without JavaScript (the overlay stays display:none).
 * Any key, click, wheel or touch skips it.
 */
const DECIDE = `try{var d=document.documentElement;if(!sessionStorage.getItem("${SEEN_KEY}")&&!matchMedia("(prefers-reduced-motion: reduce)").matches){d.classList.add("intro-play")}}catch(e){}`;

export function Intro() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = document.documentElement;
    const el = ref.current;
    if (!el || !root.classList.contains("intro-play")) return;
    try {
      sessionStorage.setItem(SEEN_KEY, "1");
    } catch {
      /* private mode: the intro may replay, which is harmless */
    }

    const finish = () => root.classList.remove("intro-play");
    const skip = () => {
      if (el.dataset.skip) return;
      el.dataset.skip = "true";
      root.classList.add("intro-skipped");
    };
    const onEnd = (e: AnimationEvent) => {
      if (e.target === el && (e.animationName === "intro-lift" || e.animationName === "intro-cut")) finish();
    };

    el.addEventListener("animationend", onEnd);
    el.addEventListener("pointerdown", skip);
    window.addEventListener("keydown", skip);
    window.addEventListener("wheel", skip, { passive: true });
    window.addEventListener("touchmove", skip, { passive: true });
    return () => {
      el.removeEventListener("animationend", onEnd);
      el.removeEventListener("pointerdown", skip);
      window.removeEventListener("keydown", skip);
      window.removeEventListener("wheel", skip);
      window.removeEventListener("touchmove", skip);
      // Leaving the page mid-intro: drop the flag so other pages are not delayed.
      // (StrictMode's simulated unmount keeps the node connected, so it is left alone.)
      if (!el.isConnected) finish();
    };
  }, []);

  return (
    <>
      {/* Static string defined above; it must run before first paint, so it is inlined. */}
      {/* eslint-disable-next-line react/no-danger */}
      <script dangerouslySetInnerHTML={{ __html: DECIDE }} />
      <div ref={ref} className="intro" aria-hidden="true" data-tone="dark">
        <div className="intro__brand">
          <svg className="intro__mark" viewBox={MARK_VIEWBOX}>
            <path className="intro__leaf" d={LEAF} strokeWidth="2.6" strokeLinejoin="round" />
            <g className="intro__eye">
              <path d={ARC_TOP} />
              <path d={ARC_BOTTOM} />
              <circle className="intro__pupil" cx={PUPIL.cx} cy={PUPIL.cy} r={PUPIL.r} />
            </g>
          </svg>
          <span className="intro__word">COAN</span>
        </div>
        <div className="intro__black" />
      </div>
    </>
  );
}
