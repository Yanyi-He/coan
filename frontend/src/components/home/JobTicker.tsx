"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Link } from "@/i18n/navigation";
import type { JobCard } from "@/lib/types";

/**
 * A slow strip of the newest real postings (from /jobs/summary), with the live total and the time of
 * the last crawl. It pauses on hover, on focus and with its own button (WCAG 2.2.2); with reduced
 * motion it is a plain scrollable row. The second copy of the list only completes the loop.
 */
export function JobTicker({ jobs, total, updated }: { jobs: JobCard[]; total: number; updated: string | null }) {
  const t = useTranslations("home.ticker");
  const locale = useLocale();
  const [paused, setPaused] = useState(false);
  if (!jobs.length) return null;

  const row = (copy: boolean) =>
    jobs.map((j) => (
      <li key={`${copy ? "b" : "a"}-${j.id}`} aria-hidden={copy || undefined}>
        <a href={j.url} target="_blank" rel="noopener noreferrer" tabIndex={copy ? -1 : undefined}>
          <span className="ticker__title" lang={j.title_lang === "en" ? "en" : undefined}>{j.title}</span>
          <span className="ticker__meta">
            <span translate="no">{j.company}</span>
            {j.location ? <span>{j.location}</span> : null}
          </span>
        </a>
      </li>
    ));

  return (
    <section className="ticker" aria-labelledby="ticker-h" data-paused={paused || undefined}>
      <div className="g-wrap ticker__head">
        <h2 id="ticker-h" className="ticker__label">{t("title")}</h2>
        <p className="ticker__stats">
          <b>{t("total", { total: new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA").format(total) })}</b>
          {updated ? <span>{t("updated", { time: updated })}</span> : null}
        </p>
        <Link className="c-link-arrow ticker__all" href="/employment/jobs">{t("all")}</Link>
        <button type="button" className="ticker__toggle" onClick={() => setPaused((v) => !v)}>
          <span className={paused ? "ticker__icon-play" : "ticker__icon-pause"} aria-hidden="true" />
          <span className="u-visually-hidden">{paused ? t("play") : t("pause")}</span>
        </button>
      </div>
      <div className="ticker__viewport">
        <ul className="ticker__track" style={{ ["--n" as string]: jobs.length }}>
          {row(false)}
          {row(true)}
        </ul>
      </div>
    </section>
  );
}
