import { getLocale, getTranslations } from "next-intl/server";

import { Photo, photoCredit } from "@/components/ui/Photo";
import { Link } from "@/i18n/navigation";

/**
 * The opening photograph of the employment page. Until the chosen workplace photo is
 * registered as `employment-hero` in photos.json, the Financial District photo stands in.
 */
export const EMPLOYMENT_HERO_PHOTO = "toronto-financial-district";

export async function EmploymentHero() {
  const [t, th, locale] = await Promise.all([getTranslations("employment"), getTranslations("home"), getLocale()]);
  const credit = photoCredit(EMPLOYMENT_HERO_PHOTO, locale, th("hero.photoBy"));
  return (
    <section className="work-hero" data-tone="dark" aria-labelledby="work-hero-h">
      <Photo id={EMPLOYMENT_HERO_PHOTO} sizes="100vw" className="work-hero__bg" priority />
      <div className="l-container work-hero__inner">
        <h2 id="work-hero-h">{t("heroTitle")}</h2>
        <div className="work-hero__actions">
          <Link className="c-btn c-btn--action" href="/assistant/career">{t("heroReview")}</Link>
          <a className="c-btn c-btn--secondary" href="#latest-jobs">{t("heroJobs")}</a>
        </div>
      </div>
      <p className="star-band__credit"><span>{credit.caption}</span><span>{credit.credit}</span></p>
    </section>
  );
}
