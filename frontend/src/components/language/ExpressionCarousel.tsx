"use client";

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import type { Expression } from "@/lib/language";
import { MarkEnglish } from "./MarkEnglish";

const INTERVAL = 7000;

/**
 * Today's eight expressions as a row of glass cards. The row scrolls and snaps on its own, so it
 * works by touch and keyboard without JavaScript; with JavaScript it also advances every seven
 * seconds. It pauses on hover, while focus is inside, and with the pause button (WCAG 2.2.2), and
 * never moves on its own when reduced motion is requested.
 */
export function ExpressionCarousel({ items }: { items: Expression[] }) {
  const t = useTranslations("language.expressions");
  // The English site explains each expression in English only; the Chinese site adds Chinese
  const zhUI = useLocale() === "zh";
  const track = useRef<HTMLOListElement>(null);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [held, setHeld] = useState(false); // hover or focus inside
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const go = useCallback(
    (next: number) => {
      const el = track.current;
      if (!el || !items.length) return;
      const target = (next + items.length) % items.length;
      const card = el.children[target] as HTMLElement | undefined;
      if (card) el.scrollTo({ left: card.offsetLeft - el.offsetLeft, behavior: reduced ? "auto" : "smooth" });
      setIndex(target);
    },
    [items.length, reduced],
  );

  const autoplay = !paused && !held && !reduced && items.length > 1;
  useEffect(() => {
    if (!autoplay) return;
    const id = window.setInterval(() => go(index + 1), INTERVAL);
    return () => window.clearInterval(id);
  }, [autoplay, go, index]);

  const onScroll = () => {
    const el = track.current;
    if (!el) return;
    const cards = Array.from(el.children) as HTMLElement[];
    const left = el.scrollLeft + el.offsetLeft;
    let nearest = 0;
    cards.forEach((c, i) => {
      if (Math.abs(c.offsetLeft - left) < Math.abs((cards[nearest]?.offsetLeft ?? 0) - left)) nearest = i;
    });
    setIndex(nearest);
  };

  if (!items.length) return null;
  return (
    <section
      className="expr"
      aria-roledescription="carousel"
      aria-label={t("carousel")}
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setHeld(false)}
    >
      <div className="expr__controls">
        {!reduced ? (
          <button type="button" className="expr__btn" aria-pressed={paused} onClick={() => setPaused((p) => !p)}>
            {paused ? t("play") : t("pause")}
          </button>
        ) : null}
        <button type="button" className="expr__btn expr__btn--icon" aria-label={t("prev")} onClick={() => go(index - 1)}>
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>
        </button>
        <button type="button" className="expr__btn expr__btn--icon" aria-label={t("next")} onClick={() => go(index + 1)}>
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>
        </button>
      </div>
      <ol ref={track} className="expr__track" onScroll={onScroll} aria-live={autoplay ? "off" : "polite"}>
        {items.map((e, i) => (
          <li key={e.id} className="expr__card glass glass--light" role="group" aria-roledescription="slide" aria-label={`${i + 1} / ${items.length}`}>
            <p className="expr__tags">
              <span>{t(`categories.${e.category}`)}</span>
              {e.register !== "neutral" ? <span className={`expr__reg expr__reg--${e.register}`}>{t(`register.${e.register}`)}</span> : null}
            </p>
            <h3 className="expr__phrase" lang="en">{e.phrase}</h3>
            {zhUI ? <p className="expr__meaning"><MarkEnglish text={e.meaning_zh} /></p> : null}
            <p className={zhUI ? "expr__meaning expr__meaning--en" : "expr__meaning"} lang="en">{e.meaning_en}</p>
            <blockquote className="expr__example">
              <p lang="en">{e.example_en}</p>
              {zhUI ? <p><MarkEnglish text={e.example_zh} /></p> : null}
            </blockquote>
            <details className="expr__origin">
              <summary>{t("origin")}</summary>
              {zhUI ? <p>{e.origin_certainty === "disputed" ? <b>{t("maybe")} </b> : null}<MarkEnglish text={e.origin_zh} /></p> : null}
              <p lang="en">{!zhUI && e.origin_certainty === "disputed" ? <b>{t("maybe")} </b> : null}{e.origin_en}</p>
              <p className="expr__source">
                {t("source")}: <a href={e.origin_source_url} target="_blank" rel="noopener noreferrer">{e.origin_source_name}</a>
              </p>
            </details>
          </li>
        ))}
      </ol>
      <div className="expr__dots">
        {items.map((e, i) => (
          <button key={e.id} type="button" aria-label={t("go", { n: i + 1 })} aria-current={i === index ? "true" : undefined}
            className="expr__dot" onClick={() => go(i)} />
        ))}
      </div>
    </section>
  );
}
