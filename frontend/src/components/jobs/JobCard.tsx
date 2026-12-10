import { useLocale, useTranslations } from "next-intl";

import { Icon } from "@/components/ui/Icon";
import { Link } from "@/i18n/navigation";
import { relativeTime } from "@/lib/format";
import type { JobCard as Job } from "@/lib/types";

/**
 * One job on dark glass. The title links out to the employer's posting (new tab); a second,
 * smaller link starts a résumé review against this job. Only data is shown: title, employer,
 * place, work mode, date and where the listing came from.
 */
export function JobCard({ job, tone = "dark" }: { job: Job; tone?: "dark" | "light" }) {
  const t = useTranslations("employment.jobs");
  const locale = useLocale();
  const mode = job.remote !== "unknown" && job.remote !== "onsite" ? t(`remote.${job.remote}`) : "";
  const place = [job.location, mode].filter(Boolean).join(" · ");
  return (
    <article className={`job-card ${tone === "dark" ? "night-card" : "day-card"}`}>
      <h3 className="job-card__title">
        <a href={job.url} target="_blank" rel="noopener noreferrer" className="job-card__link">
          {/* A job opened by its address may not have a Chinese title yet: it keeps the employer's */}
          <span {...(job.title_lang === "en" && locale !== "en" ? { lang: "en", translate: "no" as const } : {})}>{job.title}</span>
          <span className="u-visually-hidden"> ({t("opensNew")})</span>
        </a>
      </h3>
      <p className="job-card__company" translate="no">{job.company}</p>
      <p className="job-card__facts">
        {place ? <span>{place}</span> : null}
        {job.posted_at ? <time dateTime={job.posted_at}>{relativeTime(job.posted_at, locale)}</time> : null}
      </p>
      <div className="job-card__foot">
        {job.source.attribution_url ? (
          <a className="job-card__source" href={job.source.attribution_url} target="_blank" rel="noopener noreferrer">
            <span translate="no">{job.source.label}</span>
          </a>
        ) : (
          <span className="job-card__source">{t("via", { source: job.source.label })}</span>
        )}
        <Link className="job-card__review" href={`/assistant/career?job=${job.id}`}>
          {t("review")}
        </Link>
        <Icon name="external" size={16} className="job-card__out" />
      </div>
    </article>
  );
}
