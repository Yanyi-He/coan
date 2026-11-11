"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

export interface Slide {
  id: string;
  src: string;
  position: string;
  background: string;
  caption: string;
  credit: string;
}

const INTERVAL_MS = 7000;

/**
 * Full-bleed photographs that cross-fade every seven seconds. A pause button is always
 * available (WCAG 2.2.2); rotation starts paused for visitors who prefer reduced motion
 * and stops while the tab is hidden.
 */
export function HeroSlideshow({
  slides,
  labels,
}: {
  slides: Slide[];
  labels: { pause: string; photos: string; show: string };
}) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) setPlaying(false);
  }, []);

  useEffect(() => {
    if (!playing || slides.length < 2) return;
    const id = window.setInterval(() => {
      if (!document.hidden) setIndex((i) => (i + 1) % slides.length);
    }, INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [playing, slides.length, index]);

  const current = slides[index] ?? slides[0];

  return (
    <>
      <div className="hero__media">
        {slides.map((s, i) => (
          <div
            key={s.id}
            className="hero__slide"
            data-active={i === index}
            data-playing={playing}
            style={{ background: s.background, ["--tone" as string]: s.background }}
          >
            <Image
              src={s.src}
              alt=""
              fill
              sizes="100vw"
              priority={i === 0}
              quality={80}
              style={{ objectPosition: s.position }}
            />
          </div>
        ))}
      </div>

      <div className="hero__controls">
        <p className="hero__caption">
          <span>{current?.caption}</span>
          <span className="hero__credit">{current?.credit}</span>
        </p>
        <div className="hero__dots" role="group" aria-label={labels.photos}>
          {slides.map((s, i) => (
            <button
              key={s.id}
              type="button"
              className="hero__dot"
              aria-current={i === index}
              aria-label={labels.show.replace("{n}", String(i + 1)).replace("{caption}", s.caption)}
              onClick={() => setIndex(i)}
            >
              <span data-run={i === index && playing ? "true" : undefined} />
            </button>
          ))}
        </div>
        {/* A toggle keeps one name; aria-pressed says whether rotation is paused. */}
        <button
          type="button"
          className="hero__pause"
          aria-pressed={!playing}
          onClick={() => setPlaying((p) => !p)}
        >
          {playing ? (
            <svg viewBox="0 0 12 12" aria-hidden="true">
              <path d="M3 2h2v8H3zM7 2h2v8H7z" fill="currentColor" />
            </svg>
          ) : (
            <svg viewBox="0 0 12 12" aria-hidden="true">
              <path d="M3 1.5l7 4.5-7 4.5z" fill="currentColor" />
            </svg>
          )}
          <span className="u-visually-hidden">{labels.pause}</span>
        </button>
      </div>
    </>
  );
}
