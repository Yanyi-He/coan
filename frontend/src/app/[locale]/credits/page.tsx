import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { WordCredits } from "@/components/language/WordCredits";
import { PageHero } from "@/components/ui/PageHero";
import { Photo } from "@/components/ui/Photo";
import { AVATAR_CREDIT, AVATAR_PRESETS, avatarSrc } from "@/content/avatars";
import { PHOTOS, sourceName } from "@/content/photos";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "credits" });
  return { title: t("title"), alternates: alternates(locale, "/credits") };
}

const REPOSITORY_URL = "https://github.com/Yanyi-He/coan";

/**
 * Attribution for every photograph (required by the CC BY / CC BY-SA licences; given as a
 * courtesy for Unsplash photos) and the avatar library.
 */
export default async function CreditsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("credits");
  const photos = Object.values(PHOTOS);

  return (
    <>
      <PageHero title={t("title")} intro={t("lead")} tone="ink" />
      <section className="g-wrap ed-section">
        <WordCredits />
        <ul className="credits">
          {photos.map((p) => (
            <li key={p.id}>
              <Photo id={p.id} sizes="240px" className="credits__img" />
              <div>
                <p className="credits__caption">{locale === "zh" ? p.caption.zh : p.caption.en}</p>
                <dl>
                  <dt>{t("author")}</dt>
                  <dd translate="no">{p.author}</dd>
                  <dt>{t("license")}</dt>
                  {p.usage === "cover" ? (
                    <dd>{t("coverUse")}</dd>
                  ) : (
                    <dd translate="no">
                      {p.licenseUrl ? <a href={p.licenseUrl} rel="license noopener" target="_blank">{p.license}</a> : p.license}
                    </dd>
                  )}
                  {p.source ? (
                    <>
                      <dt>{t("source")}</dt>
                      <dd translate="no">
                        <a href={p.source} rel="noopener" target="_blank">{sourceName(p)}</a>
                      </dd>
                    </>
                  ) : null}
                </dl>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className="g-wrap community-section section-rule">
        <h2 className="t-h2">{t("community.title")}</h2>
        <p className="t-lead" style={{ marginTop: 18 }}>{t("community.body")}</p>
      </section>
      <section className="g-wrap ed-section ed-section--rule" aria-labelledby="avatars-h">
        <div className="g-12">
          <h2 id="avatars-h" className="t-label ed-label ed-aside-label">{t("avatars.title")}</h2>
          <div className="ed-main credits-avatars">
            <p>{t("avatars.body")}</p>
            <ul className="credits-avatars__row" aria-hidden="true">
              {AVATAR_PRESETS.slice(0, 8).map((id) => (
                <li key={id}><img src={avatarSrc(id)} alt="" width={48} height={48} loading="lazy" /></li>
              ))}
            </ul>
            <dl>
              <dt>{t("author")}</dt>
              <dd translate="no">
                <a href={AVATAR_CREDIT.styleUrl} rel="noopener" target="_blank">{AVATAR_CREDIT.style}</a>, {AVATAR_CREDIT.creator}
              </dd>
              <dt>{t("license")}</dt>
              <dd translate="no">
                <a href={AVATAR_CREDIT.licenseUrl} rel="license noopener" target="_blank">{AVATAR_CREDIT.license}</a>
              </dd>
              <dt>{t("source")}</dt>
              <dd>
                <a href={AVATAR_CREDIT.toolUrl} rel="noopener" target="_blank">DiceBear</a>
              </dd>
            </dl>
          </div>
        </div>
      </section>
      <section className="g-wrap ed-section ed-section--rule" aria-labelledby="site-h">
        <div className="g-12">
          <h2 id="site-h" className="t-label ed-label ed-aside-label">{t("site.title")}</h2>
          <div className="ed-main">
            <p>{t("site.body")}</p>
            <dl>
              <dt>{t("site.source")}</dt>
              <dd translate="no"><a href={REPOSITORY_URL} rel="noopener" target="_blank">GitHub</a></dd>
            </dl>
          </div>
        </div>
      </section>
      <section className="g-wrap ed-section ed-section--rule" aria-labelledby="map-h">
        <div className="g-12">
          <h2 id="map-h" className="t-label ed-label ed-aside-label">{t("map.title")}</h2>
          <div className="ed-main">
            <p>{t("map.body")}</p>
            <dl>
              <dt>{t("map.places")}</dt>
              <dd translate="no">
                <a href="https://www.geonames.org/" rel="noopener" target="_blank">GeoNames</a>,{" "}
                <a href="https://creativecommons.org/licenses/by/4.0/" rel="license noopener" target="_blank">CC BY 4.0</a>
              </dd>
              <dt>{t("map.land")}</dt>
              <dd translate="no">
                <a href="https://github.com/toddkarin/global-land-mask" rel="noopener" target="_blank">global-land-mask</a>{" "}
                (MIT), NOAA GLOBE
              </dd>
            </dl>
          </div>
        </div>
      </section>
    </>
  );
}
