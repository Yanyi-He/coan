import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

/**
 * Seven ways COAN helps with work. Every lane leads somewhere real: a COAN feature, a page on
 * this site, or an official programme (links checked 2026-11-18, see CONTENT-SOURCES.md).
 */
const LANES = [
  { key: "resume", href: "/assistant/career" },
  { key: "jobs", href: "/employment/jobs" },
  { key: "interview", href: "/mentorship/people?role=mentor&topic=interview" },
  { key: "network", href: "/events?category=networking" },
  { key: "credentials", href: "https://www.ontario.ca/page/adult-learning-ontario-bridge-training-program", external: true },
  { key: "youth", href: "https://www.canada.ca/en/services/jobs/youth.html", external: true },
  { key: "employers", href: "/contact?topic=partnership" },
] as const;

function Arrow({ external }: { external?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      {external ? <path d="M7 17L17 7M9 7h8v8" /> : <path d="M5 12h14M13 6l6 6-6 6" />}
    </svg>
  );
}

export async function HelpLanes() {
  const t = await getTranslations("employment.help");
  return (
    <section className="community-section" aria-labelledby="help-h">
      <div className="section-row"><h2 id="help-h" className="t-h2">{t("title")}</h2></div>
      <ul className="help-grid">
        {LANES.map((lane) => {
          const external = "external" in lane && lane.external;
          const body = (
            <>
              <h3>{t(lane.key)}</h3>
              <span className="help-card__go"><Arrow external={external} /></span>
            </>
          );
          return (
            <li key={lane.key} style={{ display: "flex" }}>
              {external ? (
                <a className="day-card help-card" href={lane.href} target="_blank" rel="noopener noreferrer" style={{ flex: 1 }}>{body}</a>
              ) : (
                <Link className="day-card help-card" href={lane.href} style={{ flex: 1 }}>{body}</Link>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
