import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PersonCard } from "@/components/mentorship/PersonCard";
import { CanadaCommunityMap } from "@/components/mentorship/CanadaCommunityMap";
import { ArrowDot, Cta } from "@/components/ui/Cta";
import { PageHead } from "@/components/ui/PageHead";
import { LoadState } from "@/components/ui/LoadState";
import { RetryButton } from "@/components/ui/RetryButton";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { Link } from "@/i18n/navigation";
import type { MentorCard, PublicProfile } from "@/lib/types";
import { backend } from "@/server/backend";
import { loadDirectory, parseRole } from "@/server/mentorship";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "mentorship" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/mentorship") };
}

type Recommended = MentorCard & { match_score: number; match_breakdown: Record<string, number> };

function toPublic(m: MentorCard): PublicProfile {
  return {
    id: m.id,
    role: "mentor",
    user: m.user,
    headline: m.headline,
    bio: m.bio,
    topics: m.offers,
    occupation: m.occupation,
    industry: m.industry,
    city: m.city,
    province: m.province,
    languages: m.languages,
    years_in_canada: m.years_in_canada,
    is_open: m.is_open,
    spots_left: m.spots_left,
    created_at: "",
    demo: m.demo,
    machine_translated: m.machine_translated,
  };
}

/**
 * Mentorship programme: the public directory of people who have signed up comes first,
 * then what is public and what stays private, how matching works and the two ways in.
 */
export default async function MentorshipPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ show?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { show } = await searchParams;
  const role = parseRole(show);
  const [t, tp, session] = await Promise.all([
    getTranslations("mentorship"),
    getTranslations("mentorship.people"),
    getSession(),
  ]);
  const [tc, tb] = await Promise.all([getTranslations("common"), getTranslations("bands.mentorship")]);
  const [dir, recommended] = await Promise.all([
    loadDirectory(locale, { role }, 1, 6),
    session
      ? backend<{ results: Recommended[] }>("/mentorship/mentors/recommended").catch(() => null)
      : Promise.resolve(null),
  ]);
  const picks = (recommended?.results ?? []).slice(0, 3);
  const steps = t.raw("steps") as { title: string; body: string }[];
  const shown = t.raw("privacy.publicItems") as string[];
  const hidden = t.raw("privacy.privateItems") as string[];

  return (
    <>
      <PageHead title={t("title")} actions={<div className="mentorship-intro-actions">
        <Link className="c-btn c-btn--primary" href="/mentorship/people?role=mentor">{t("hero.mentee.label")}</Link>
        <Link className="c-btn c-btn--secondary" href="/mentorship/apply?role=mentor">{t("hero.mentor.cta")}</Link>
      </div>} />

      {/* The people, on a pale field so the glass cards have something to frost */}
      <div className="daylight mentor-field">
        {picks.length ? (
          <section className="g-wrap ed-section" aria-labelledby="picks-h">
            <div className="dir-head">
              <div>
                <h2 id="picks-h" className="t-label ed-label">{t("recommendedTitle")}</h2>
                <p className="dir-head__lead">{t("recommendedLead")}</p>
              </div>
            </div>
            <div className="person-grid">
              {picks.map((m) => (
                <PersonCard key={m.id} person={toPublic(m)} canRequest fit={{ score: m.match_score, breakdown: m.match_breakdown }} />
              ))}
            </div>
          </section>
        ) : null}

        {/* The directory: everyone who signed up and agreed to be listed */}
        <section className="g-wrap ed-section dir" id="people" aria-labelledby="people-h">
          <div className="dir-head">
            <div>
              <h2 id="people-h" className="t-h2">{tp("label")}</h2>
            </div>
            <nav className="c-tabs dir-tabs" aria-label={tp("tabsLabel")}>
              <Link href="/mentorship?show=mentor#people" aria-current={role === "mentor" ? "page" : undefined}>
                {tp("tabMentors")} {!dir.unavailable || dir.demo ? <span className="dir-tabs__n">{dir.counts.mentor}</span> : null}
              </Link>
              <Link href="/mentorship?show=mentee#people" aria-current={role === "mentee" ? "page" : undefined}>
                {tp("tabMentees")} {!dir.unavailable || dir.demo ? <span className="dir-tabs__n">{dir.counts.mentee}</span> : null}
              </Link>
            </nav>
          </div>
          {dir.unavailable ? <LoadState title={tp("loadError")} body={dir.demo ? tp("sampleOffline") : tp("loadErrorBody")} error>
            <RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />
          </LoadState> : null}
          {dir.demo || dir.results.some((p) => p.demo) ? <p className="demo-note" role="note">{tp("demoNote")}</p> : null}
          {dir.results.length ? (
            <div className="person-grid">
              {dir.results.map((p) => (
                <PersonCard key={p.id} person={p} canRequest={Boolean(session)} />
              ))}
            </div>
          ) : !dir.unavailable ? (
            <div className="dir-empty">
              <p className="t-h4">{role === "mentor" ? tp("emptyMentors") : tp("emptyMentees")}</p>
              <Link className="c-btn" href={`/mentorship/apply?role=${role}`}>
                {role === "mentor" ? t("roles.mentor.cta") : t("roles.mentee.cta")}
              </Link>
            </div>
          ) : null}
          {dir.results.length ? (
            <div className="dir-foot">
              <Cta href={`/mentorship/people?role=${role}`}>
                {dir.count > dir.results.length
                  ? role === "mentor" ? tp("allMentors", { n: dir.count }) : tp("allMentees", { n: dir.count })
                  : tp("openDirectory")}
              </Cta>
            </div>
          ) : null}
        </section>
      </div>

      <div className="l-container community-section"><CanadaCommunityMap /></div>

      {/* What is public, what stays private, how it works and the two ways in */}
      <div className="daylight daylight--warm mentor-field">
        <section className="g-wrap ed-section" id="privacy" aria-labelledby="privacy-h">
          <div className="g-12">
            <h2 id="privacy-h" className="t-label ed-label ed-aside-label">{t("privacy.label")}</h2>
            <div className="ed-main privacy-grid glass glass--light">
              <div className="privacy-block">
                <h3 className="t-h4">{t("privacy.publicTitle")}</h3>
                <ul>{shown.map((x) => <li key={x}>{x}</li>)}</ul>
              </div>
              <div className="privacy-block privacy-block--private">
                <h3 className="t-h4">{t("privacy.privateTitle")}</h3>
                <ul>{hidden.map((x) => <li key={x}>{x}</li>)}</ul>
              </div>
              <div className="privacy-block privacy-block--mail">
                <h3 className="t-h4">{t("privacy.matchTitle")}</h3>
                <p>{t("privacy.matchBody")}</p>
              </div>
            </div>
          </div>
        </section>

        <section className="g-wrap ed-section" aria-labelledby="how-h">
          <div className="g-12">
            <h2 id="how-h" className="t-label ed-label ed-aside-label">{t("howTitle")}</h2>
            <ol className="ed-main step-rail glass glass--light">
              {steps.map((s, i) => (
                <li key={s.title}>
                  <span className="step-rail__node" aria-hidden="true">{i + 1}</span>
                  <h3>{s.title}</h3>
                  <p>{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Two ways in */}
        <section className="g-wrap ed-section" aria-labelledby="roles-h">
          <h2 id="roles-h" className="u-visually-hidden">{t("rolesTitle")}</h2>
          <div className="roles-split">
            {(["mentee", "mentor"] as const).map((r) => (
              <div key={r} className={`roles-split__item roles-split__item--${r} glass glass--light glass--lift`}>
                <h3 className="t-h2">{t(`roles.${r}.title`)}</h3>
                <p>{t(`roles.${r}.body`)}</p>
                <ul>{(t.raw(`roles.${r}.points`) as string[]).map((p) => <li key={p}>{p}</li>)}</ul>
                <Link className="roles-split__cta" href={`/mentorship/apply?role=${r}`}>
                  <ArrowDot />
                  {t(`roles.${r}.cta`)}
                </Link>
              </div>
            ))}
          </div>
        </section>
      </div>
      <PhotoBand photo="algonquin-autumn-lake" locale={locale} title={tb("title")} />
    </>
  );
}
