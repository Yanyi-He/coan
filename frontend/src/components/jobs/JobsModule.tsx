"use client";

import { useLocale, useTranslations } from "next-intl";
import { type KeyboardEvent, useId, useRef, useState } from "react";

import { LoadState } from "@/components/ui/LoadState";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { JOB_CATEGORIES, type JobCategory, type JobSummary } from "@/lib/types";

import { JobCard } from "./JobCard";

/**
 * "Latest jobs" on the employment page: a tab per category (with its count) and the newest
 * postings in the chosen one. Arrow keys move between tabs (WAI-ARIA tabs pattern). The data comes
 * from the server page; `summary` is null when the API is unavailable.
 */
export function JobsModule({ summary, retry }: { summary: JobSummary | null; retry?: React.ReactNode }) {
  const t = useTranslations("employment.jobs");
  const tc = useTranslations("common");
  const locale = useLocale();
  const base = useId();
  const firstWithJobs = summary?.categories.find((c) => c.count > 0)?.key ?? "it";
  const [active, setActive] = useState<JobCategory>(firstWithJobs);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  const heading = (
    <div className="section-row">
      <h2 id="jobs-h" className="t-h2">{t("title")}</h2>
      <div className="jobs-module__meta">
        {summary?.updated_at ? (
          <span className="t-meta">
            {t("updated", { date: formatDate(summary.updated_at, locale, { hour: "numeric", minute: "2-digit" }) })}
          </span>
        ) : null}
        <Link className="text-link" href="/employment/jobs">{t("viewAll")}</Link>
      </div>
    </div>
  );

  if (!summary) {
    return (
      <section id="latest-jobs" className="community-section jobs-module" aria-labelledby="jobs-h">
        {heading}
        <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error>{retry}</LoadState>
      </section>
    );
  }
  if (summary.total === 0) {
    return (
      <section id="latest-jobs" className="community-section jobs-module" aria-labelledby="jobs-h">
        {heading}
        <LoadState title={t("noneYet")} />
      </section>
    );
  }

  const byKey = new Map(summary.categories.map((c) => [c.key, c]));
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const last = JOB_CATEGORIES.length - 1;
    const next =
      e.key === "ArrowRight" ? (index === last ? 0 : index + 1)
      : e.key === "ArrowLeft" ? (index === 0 ? last : index - 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? last
      : null;  // prettier-ignore
    if (next === null) return;
    e.preventDefault();
    setActive(JOB_CATEGORIES[next]!);
    tabs.current[next]?.focus();
  };
  const current = byKey.get(active);

  return (
    <section id="latest-jobs" className="community-section jobs-module" aria-labelledby="jobs-h">
      {heading}
      <div className="jobs-tabs" role="tablist" aria-label={t("tabsLabel")}>
        {JOB_CATEGORIES.map((key, i) => {
          const selected = key === active;
          return (
            <button
              key={key}
              ref={(el) => {
                tabs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`${base}-tab-${key}`}
              aria-selected={selected}
              aria-controls={`${base}-panel`}
              tabIndex={selected ? 0 : -1}
              className="jobs-tabs__tab"
              onClick={() => setActive(key)}
              onKeyDown={(e) => onKey(e, i)}
            >
              {t(`categories.${key}`)}
              <span className="jobs-tabs__count">{byKey.get(key)?.count ?? 0}</span>
            </button>
          );
        })}
      </div>
      <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-tab-${active}`} className="jobs-panel">
        {current && current.latest.length ? (
          <ul className="job-grid">
            {current.latest.map((job) => (
              <li key={job.id}>
                <JobCard job={job} />
              </li>
            ))}
          </ul>
        ) : (
          <LoadState title={t("empty")} />
        )}
      </div>
    </section>
  );
}
