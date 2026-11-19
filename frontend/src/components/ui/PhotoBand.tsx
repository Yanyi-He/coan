import { getTranslations } from "next-intl/server";

import { Photo, photoCredit } from "@/components/ui/Photo";
import { Link } from "@/i18n/navigation";

/**
 * A closing photograph for business pages: an inset card with rounded corners, the photo
 * drifting slowly behind a heading and (optionally) one action, with the credit in the corner.
 */
export async function PhotoBand({
  photo,
  title,
  locale,
  cta,
}: {
  photo: string;
  title: string;
  locale: string;
  cta?: { href: string; label: string };
}) {
  const t = await getTranslations("home.hero");
  const credit = photoCredit(photo, locale, t("photoBy"));
  return (
    <section className="star-band star-band--cta photo-band" data-tone="dark">
      <Photo id={photo} sizes="(max-width: 860px) 100vw, 96vw" className="star-band__bg" alt={credit.caption} />
      <div className="l-container star-band__inner">
        <h2 className="t-h1">{title}</h2>
        {cta ? (
          <Link className="c-btn c-btn--primary" href={cta.href}>
            {cta.label}
          </Link>
        ) : null}
      </div>
      <p className="star-band__credit">
        <span>{credit.caption}</span>
        <span>{credit.credit}</span>
      </p>
    </section>
  );
}
