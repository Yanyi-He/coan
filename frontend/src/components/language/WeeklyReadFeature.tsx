import { getLocale, getTranslations } from "next-intl/server";

import { LogoMark } from "@/components/brand/Logo";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import type { LatestWeekly } from "@/lib/language";

/** A week is a calendar date; read it at noon UTC so no time zone moves it to the day before. */
export const weekNoon = (week: string) => `${week}T12:00:00Z`;

/**
 * This week's reading, laid out like the home page's book of the month: a sheet of newsprint
 * (drawn, not a photo) that leans back and settles on hover, and beside it the facts, a summary
 * and the way into the reader. The seal marks the week.
 */
export async function WeeklyReadFeature({ latest }: { latest: LatestWeekly | null }) {
  const [t, locale] = await Promise.all([getTranslations("language.weekly"), getLocale()]);
  const card = latest?.full_text ?? null;
  const guided = latest?.guided ?? null;
  return (
    <section id="weekly" className="wk" aria-labelledby="wk-h">
      <div className="l-container">
        <h2 id="wk-h" className="wk__heading">{t("label")}</h2>
        {card ? (
          <article className="wk__card">
            <div className="wk__stage" aria-hidden="true">
              <div className="wk__paper">
                <span className="wk__masthead" />
                <span className="wk__headline" lang="en">{card.title}</span>
                <span className="wk__cols">{Array.from({ length: 18 }, (_, i) => <i key={i} />)}</span>
              </div>
            </div>
            <div className="wk__body">
              <div className="wk__seal" role="img" aria-label={t("weekOf", { date: formatDate(weekNoon(card.week), locale) })}>
                <svg viewBox="0 0 120 120" className="wk__seal-ring" aria-hidden="true">
                  <defs><path id="wk-seal-path" d="M60 60m-46 0a46 46 0 1 1 92 0a46 46 0 1 1-92 0" /></defs>
                  <circle cx="60" cy="60" r="57" />
                  <circle cx="60" cy="60" r="36" />
                  <text><textPath href="#wk-seal-path" textLength="288" lengthAdjust="spacing">{t("seal")}</textPath></text>
                </svg>
                <span className="wk__seal-core" aria-hidden="true">
                  <LogoMark className="wk__seal-mark" />
                  <span>{formatDate(weekNoon(card.week), locale, { year: undefined })}</span>
                </span>
              </div>
              <h3 className="wk__title" lang="en">{card.title}</h3>
              <p className="wk__byline">{[card.author, card.source].filter(Boolean).join(" · ")}</p>
              <p className="wk__facts">
                {card.meta.cefr ? <span>{t("level", { cefr: card.meta.cefr })}</span> : null}
                {card.meta.word_count ? <span>{t("words", { n: card.meta.word_count })}</span> : null}
                {card.meta.read_minutes ? <span>{t("minutes", { n: card.meta.read_minutes })}</span> : null}
              </p>
              {card.summary?.zh || card.summary?.en ? (
                <p className="wk__summary">{locale === "zh" ? card.summary.zh || card.summary.en : card.summary.en}</p>
              ) : null}
              <div className="wk__actions">
                <Link className="c-btn c-btn--action" href={`/language/weekly/${card.week}`}>{t("start")}</Link>
                <Link className="text-link" href="/language/weekly">{t("archive")}</Link>
              </div>
              {guided ? (
                <p className="wk__guided">
                  {t("guided")}: <Link href={`/language/weekly/${guided.week}?mode=guided`}>{guided.title}</Link>
                </p>
              ) : null}
            </div>
          </article>
        ) : (
          <div className="wk__empty">
            <p>{t("none")}</p>
            <Link className="text-link" href="/language/weekly">{t("archive")}</Link>
          </div>
        )}
      </div>
    </section>
  );
}
