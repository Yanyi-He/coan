import type { Metadata } from "next";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";

import { AgentSymbol } from "@/components/assistant/AgentSymbol";
import { LogoEngraving } from "@/components/brand/Logo";
import { ExpressionCarousel } from "@/components/language/ExpressionCarousel";
import { SpeakingPartnerCard } from "@/components/language/SpeakingPartnerCard";
import { WeeklyReadFeature } from "@/components/language/WeeklyReadFeature";
import { LoadState } from "@/components/ui/LoadState";
import { FlowSteps } from "@/components/ui/FlowSteps";
import { PageHead } from "@/components/ui/PageHead";
import { Photo, photoCredit } from "@/components/ui/Photo";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { RetryButton } from "@/components/ui/RetryButton";
import { CLASS_LINKS, LANGUAGE_PHOTOS, TEST_LINKS, WORD_ATLAS_URL } from "@/content/language";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import type { LatestWeekly, SpeakingSlots, TodaysExpressions } from "@/lib/language";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "language" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/language") };
}

function Arrow({ external }: { external?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      {external ? <path d="M7 17L17 7M9 7h8v8" /> : <path d="M5 12h14M13 6l6 6-6 6" />}
    </svg>
  );
}

/**
 * Language learning: a study photograph → four ways in → the speaking coach (soon) on the night
 * ground → this week's reading on warm paper → today's expressions → practise with a local on the
 * lake band → official classes and tests → a closing photograph. COAN runs no classes; the
 * learning here is AI-led reading and practice, plus a few volunteer speaking slots.
 * The three live blocks (reading, expressions, slots) fail independently.
 */
export default async function LanguagePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tc, th, current, weekly, expressions, slots] = await Promise.all([
    getTranslations("language"), getTranslations("common"), getTranslations("home"), getLocale(),
    backend<LatestWeekly>("/language/weekly", { auth: false, revalidate: 600 }).catch(() => null),
    backend<TodaysExpressions>("/language/expressions/today", { auth: false, revalidate: 600 }).catch(() => null),
    backend<SpeakingSlots>("/language/speaking/slots").catch(() => null),
  ]);
  const hero = photoCredit(LANGUAGE_PHOTOS.hero, current, th("hero.photoBy"));
  const flow = t.raw("coach.flow") as string[];
  const retry = <RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />;
  const weeklyHref = weekly?.full_text ? `/language/weekly/${weekly.full_text.week}` : "#weekly";

  const entries = [
    { key: "words", href: WORD_ATLAS_URL, external: true, status: t("entries.words.status"), symbol: "career" as const },
    { key: "coach", href: "/assistant/language", status: t("entries.coach.status"), symbol: "language" as const },
    { key: "weekly", href: weeklyHref, status: weekly?.full_text?.title ?? t("weekly.none"), statusLang: weekly?.full_text?.title ? "en" : undefined, symbol: "settlement" as const },
    { key: "daily", href: "#expressions", status: t("entries.daily.status", { n: expressions?.items.length ?? 0 }), symbol: "wellbeing" as const },
  ];

  return (
    <>
      <PageHead title={t("title")} />
      <section className="work-hero lang-hero" data-tone="dark" aria-labelledby="lang-hero-h">
        <Photo id={LANGUAGE_PHOTOS.hero} sizes="100vw" className="work-hero__bg" priority />
        <div className="l-container work-hero__inner">
          <h2 id="lang-hero-h">{t("heroTitle")}</h2>
          <div className="work-hero__actions">
            <Link className="c-btn c-btn--action" href={weeklyHref}>{t("heroRead")}</Link>
            <Link className="c-btn c-btn--secondary" href="/assistant/language">{t("heroSpeak")}</Link>
          </div>
        </div>
        <p className="star-band__credit"><span>{hero.caption}</span><span>{hero.credit}</span></p>
      </section>

      <div className="daylight">
        <div className="l-container">
          <section className="community-section" aria-labelledby="entries-h">
            <h2 id="entries-h" className="u-visually-hidden">{t("entries.title")}</h2>
            <ul className="help-grid lang-entries">
              {entries.map((e) => {
                const body = (
                  <>
                    <span className="lang-entry__mark"><AgentSymbol kind={e.symbol} /></span>
                    <h3>{t(`entries.${e.key}.title`)}</h3>
                    <p className="lang-entry__status" lang={e.statusLang}>{e.status}</p>
                    <span className="help-card__go"><Arrow external={e.external} /></span>
                  </>
                );
                return (
                  <li key={e.key} style={{ display: "flex" }}>
                    {e.external ? (
                      <a className="day-card help-card lang-entry" href={e.href} target="_blank" rel="noopener noreferrer" style={{ flex: 1 }}>{body}</a>
                    ) : e.href.startsWith("#") ? (
                      <a className="day-card help-card lang-entry" href={e.href} style={{ flex: 1 }}>{body}</a>
                    ) : (
                      <Link className="day-card help-card lang-entry" href={e.href} style={{ flex: 1 }}>{body}</Link>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      </div>

      <div className="night" data-tone="dark">
        <div className="l-container showcase">
          <div className="section-row"><h2 className="t-h2">{t("coach.title")}</h2></div>
          <FlowSteps steps={flow} label={t("coach.title")} />
          <div className="showcase__cta">
            <span className="showcase__status">{t("coach.status")}</span>
            <Link className="text-link" href="/assistant/language">{t("coach.more")}</Link>
          </div>
        </div>
      </div>

      <WeeklyReadFeature latest={weekly} />

      <div className="daylight" id="expressions">
        <div className="l-container">
          <section className="community-section" aria-labelledby="expr-h">
            <div className="section-row">
              <h2 id="expr-h" className="t-h2">{t("expressions.title")}</h2>
              {expressions ? <span className="t-meta">{formatDate(`${expressions.date}T12:00:00Z`, current)}</span> : null}
            </div>
            {expressions ? <ExpressionCarousel items={expressions.items} />
              : <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error>{retry}</LoadState>}
          </section>
        </div>
      </div>

      <section id="speaking" className="lake-field agent-band" data-tone="dark" aria-labelledby="speak-h">
        <LogoEngraving className="lake-field__lines" />
        <div className="l-container">
          <article className="speak-card glass glass--dark">
            <div className="speak-card__media">
              <Photo id={LANGUAGE_PHOTOS.speaking} sizes="(max-width: 860px) 92vw, 440px" className="speak-card__img" />
            </div>
            <div className="speak-card__body">
              <h2 id="speak-h">{t("speaking.title")}</h2>
              {slots ? <SpeakingPartnerCard initial={slots} />
                : <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error>{retry}</LoadState>}
            </div>
          </article>
        </div>
      </section>

      <div className="daylight">
        <div className="l-container">
          <section className="community-section lang-links" aria-labelledby="courses-h">
            <div className="section-row"><h2 id="courses-h" className="t-h2">{t("courses.title")}</h2></div>
            <div className="lang-links__cols">
              <div>
                <h3 className="t-label">{t("courses.classes")}</h3>
                <ul className="link-list">
                  {CLASS_LINKS.map((l) => (
                    <li key={l.key}><a href={l.href} target="_blank" rel="noopener noreferrer">{t(`courses.${l.key}`)}<Arrow external /></a></li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="t-label">{t("courses.tests")}</h3>
                <ul className="link-list">
                  {TEST_LINKS.map((l) => (
                    <li key={l.name}><a href={l.href} target="_blank" rel="noopener noreferrer" lang="en">{l.name}<Arrow external /></a></li>
                  ))}
                </ul>
              </div>
            </div>
          </section>
        </div>
      </div>

      <PhotoBand photo={LANGUAGE_PHOTOS.closing} title={t("closing")} locale={current} cta={{ href: "/language#expressions", label: t("closingCta") }} />
    </>
  );
}
