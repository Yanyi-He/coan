import type { Metadata } from "next";
import Image from "next/image";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Cta } from "@/components/ui/Cta";
import { PageHero } from "@/components/ui/PageHero";
import { Link } from "@/i18n/navigation";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("about");
  return { title: t("title"), description: t("description") };
}

const DEPARTMENTS = ["board", "technical", "campus", "volunteers", "content"] as const;
const POLICIES = ["privacy", "terms", "accessibility"] as const;

export default async function AboutPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("about");
  const values = t.raw("values.items") as { word: string; body: string }[];
  const mission = t.raw("mission.body") as string[];

  return (
    <>
      <PageHero title={t("title")} intro={t("intro")}>
        <div className="page-hero__link">
          <h2 className="t-label">{t("links.mission.label")}</h2>
          <p>{t("links.mission.body")}</p>
          <a href="#mission">{t("links.mission.cta")}</a>
        </div>
        <div className="page-hero__link">
          <h2 className="t-label">{t("links.team.label")}</h2>
          <p>{t("links.team.body")}</p>
          <Link href="/volunteer">{t("links.team.cta")}</Link>
        </div>
      </PageHero>

      {/* Who we are, with the partnership note pinned on the right */}
      <section className="g-wrap ed-section" aria-labelledby="who-h">
        <div className="g-12 who">
          <div className="who__text">
            <h2 id="who-h" className="t-label ed-label">{t("who.label")}</h2>
            <p className="t-statement">{t("who.statement")}</p>
          </div>
          <aside className="note-card" aria-labelledby="partners-h">
            <h3 id="partners-h">{t("who.partners.label")}</h3>
            <p>{t("who.partners.body")}</p>
            <a href="mailto:hello@coan.ca">{t("who.partners.cta")}</a>
          </aside>
        </div>
      </section>

      {/* Values, ruled like a row of figures */}
      <section className="g-wrap" aria-labelledby="values-h">
        <h2 id="values-h" className="u-visually-hidden">{t("values.title")}</h2>
        <ol className="pillars pillars--4">
          {values.map((v, i) => (
            <li key={v.word}>
              <span className="pillars__num" aria-hidden="true">0{i + 1}</span>
              <span className="pillars__word">{v.word}</span>
              <p>{v.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Mission: text beside a photograph that bleeds to the right edge */}
      <section id="mission" className="ed-section split" aria-labelledby="mission-h">
        <div className="g-wrap g-12">
          <div className="split__text">
            <span className="tag">{t("mission.label")}</span>
            <h2 id="mission-h" className="t-h1">{t("mission.title")}</h2>
            <div className="split__body">
              {mission.map((p) => (
                <p key={p.slice(0, 24)}>{p}</p>
              ))}
              <h3 className="t-label ed-label">{t("bridge.label")}</h3>
              <p>{t("bridge.body")}</p>
            </div>
            <Cta href="/volunteer">{t("cta.button")}</Cta>
          </div>
          <figure className="split__figure">
            <div className="c-photo" style={{ height: "100%", minHeight: 400 }}><Image src="/images/community/planting-2026-team.jpg" alt={locale === "zh" ? "在植树现场认识彼此" : "Meeting neighbours at a community planting day"} fill sizes="(max-width: 900px) 100vw, 50vw" style={{ objectFit: "cover" }} /></div>
            <figcaption>
              {locale === "zh" ? "一起做事，慢慢熟悉。" : "Working together. Getting to know one another."}
              <span>{locale === "zh" ? "图片由 COAN 提供" : "Photograph supplied by COAN"}</span>
            </figcaption>
          </figure>
        </div>
      </section>

      {/* Structure: an expandable list of departments (from the organization's mandate document) */}
      <section className="g-wrap ed-section" aria-labelledby="structure-h">
        <div className="g-12">
          <h2 id="structure-h" className="t-label ed-label ed-aside-label">{t("structure.label")}</h2>
          <div className="ed-main">
            <p className="t-statement structure__lead">{t("structure.lead")}</p>
            <ul className="accordion">
              {DEPARTMENTS.map((d) => (
                <li key={d}>
                  <details>
                    <summary>
                      <span className="accordion__name">{t(`structure.${d}.name`)}</span>
                      <span className="accordion__summary">{t(`structure.${d}.summary`)}</span>
                      <span className="accordion__icon" aria-hidden="true" />
                    </summary>
                    <p>{t(`structure.${d}.body`)}</p>
                  </details>
                </li>
              ))}
            </ul>
            <p className="structure__note">{t("structure.coordination")}</p>
          </div>
        </div>
      </section>

      {/* Policies */}
      <section className="g-wrap ed-section ed-section--rule" aria-labelledby="policies-h">
        <div className="g-12">
          <h2 id="policies-h" className="t-label ed-label ed-aside-label">{t("policies.label")}</h2>
          <div className="ed-main policies">
            {POLICIES.map((s) => (
              <div key={s} id={s}>
                <h3 className="t-h3">{t(`policies.${s}.title`)}</h3>
                <p>{t(`policies.${s}.body`)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="cta-band" data-tone="dark" aria-labelledby="cta-h">
        <div className="g-wrap g-12">
          <h2 id="cta-h" className="t-h1 cta-band__title">{t("cta.title")}</h2>
          <div className="cta-band__body">
            <p>{t("cta.body")}</p>
            <Cta href="/volunteer" tone="light">{t("cta.button")}</Cta>
          </div>
        </div>
      </section>
    </>
  );
}
