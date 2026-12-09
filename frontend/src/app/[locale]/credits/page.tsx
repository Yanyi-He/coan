import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PageHero } from "@/components/ui/PageHero";
import { Photo } from "@/components/ui/Photo";
import { AVATAR_CREDIT, AVATAR_PRESETS, avatarSrc } from "@/content/avatars";
import { PHOTOS, sourceName } from "@/content/photos";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "credits" });
  return { title: t("title") };
}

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
        <ul className="credits">
          {photos.map((p) => (
            <li key={p.id}>
              <Photo id={p.id} sizes="240px" className="credits__img" />
              <div>
                <p className="credits__caption">{locale === "zh" ? p.caption.zh : p.caption.en}</p>
                <dl>
                  <dt>{t("author")}</dt>
                  <dd>{p.author}</dd>
                  <dt>{t("license")}</dt>
                  <dd>
                    {p.licenseUrl ? <a href={p.licenseUrl} rel="license noopener" target="_blank">{p.license}</a> : p.license}
                  </dd>
                  {p.source ? (
                    <>
                      <dt>{t("source")}</dt>
                      <dd>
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
        <h2 className="t-h2">{locale === "zh" ? "社区活动照片" : "Community photographs"}</h2>
        <p className="t-lead" style={{ marginTop: 18 }}>{locale === "zh" ? "植树活动照片由 COAN 提供。2025 年的照片用于往期回顾，另外三张记录了 2026 年 10 月 18 日的活动。" : "Tree-planting photographs were provided by COAN. The 2025 photograph illustrates the archive; the other three document 18 October 2026."}</p>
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
              <dd>
                <a href={AVATAR_CREDIT.styleUrl} rel="noopener" target="_blank">{AVATAR_CREDIT.style}</a>, {AVATAR_CREDIT.creator}
              </dd>
              <dt>{t("license")}</dt>
              <dd>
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
      <section className="g-wrap ed-section ed-section--rule" aria-labelledby="map-h">
        <div className="g-12">
          <h2 id="map-h" className="t-label ed-label ed-aside-label">{t("map.title")}</h2>
          <div className="ed-main">
            <p>{t("map.body")}</p>
            <dl>
              <dt>{t("map.places")}</dt>
              <dd>
                <a href="https://www.geonames.org/" rel="noopener" target="_blank">GeoNames</a>,{" "}
                <a href="https://creativecommons.org/licenses/by/4.0/" rel="license noopener" target="_blank">CC BY 4.0</a>
              </dd>
              <dt>{t("map.land")}</dt>
              <dd>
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
