import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ArrowDot } from "@/components/ui/Cta";
import { Photo } from "@/components/ui/Photo";
import { ApplyForm } from "@/components/volunteer/ApplyForm";
import { Link } from "@/i18n/navigation";
import { ROLE_PHOTOS, VOLUNTEER_ROLES, isVolunteerRole } from "@/lib/volunteer";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("volunteer");
  return { title: t("title"), description: t("description") };
}

/**
 * Volunteer recruitment, laid out after The Ocean Cleanup's "Join the cleanup" band:
 * white role cards with a round photo on a blue field, then how it works and the form.
 */
export default async function VolunteerPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ role?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { role } = await searchParams;
  const t = await getTranslations("volunteer");
  const steps = t.raw("how.steps") as { title: string; body: string }[];

  return (
    <>
      <section className="vol-band" data-tone="dark" aria-labelledby="vol-h">
        <div className="join-band__inner">
          <p className="t-label vol-band__label">{t("label")}</p>
          <h1 id="vol-h" className="join-band__title">
            {t("titleLight")}<b>{t("titleBold")}</b>
          </h1>
          <p className="join-band__lead">{t("lead")}</p>
          <ul className="join-cards role-cards">
            {VOLUNTEER_ROLES.map((r) => (
              <li key={r} className="join-card" id={`role-${r}`}>
                <Photo id={ROLE_PHOTOS[r]} sizes="160px" className="join-card__img" />
                <h2>{t(`roles.${r}.title`)}</h2>
                <p className="role-card__other" lang={locale === "zh" ? "en" : "zh-CN"}>
                  {t(`roles.${r}.other`)}
                </p>
                <p>{t(`roles.${r}.body`)}</p>
                <p className="role-card__tags">
                  <span className="tag">{t("tags.volunteer")}</span>
                  {r === "web_developer" ? <span className="tag">{t("tags.leadInPlace")}</span> : null}
                </p>
                <ul className="join-card__links">
                  <li>
                    <Link href={`/volunteer?role=${r}#apply`}>
                      <ArrowDot />
                      {t("apply")}
                    </Link>
                  </li>
                </ul>
              </li>
            ))}
          </ul>
          <p className="vol-band__note">{t("note")}</p>
        </div>
      </section>

      <section className="g-wrap ed-section" aria-labelledby="how-h">
        <div className="g-12">
          <h2 id="how-h" className="t-label ed-label ed-aside-label">{t("how.label")}</h2>
          <ol className="ed-main how-steps">
            {steps.map((s, i) => (
              <li key={s.title}>
                <span className="pillars__num" aria-hidden="true">0{i + 1}</span>
                <h3 className="t-h2">{s.title}</h3>
                <p>{s.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="apply" className="g-wrap ed-section ed-section--rule apply" aria-labelledby="apply-h">
        <div className="g-12">
          <div className="ed-aside-label">
            <p className="t-label ed-label">{t("form.label")}</p>
          </div>
          <div className="ed-main">
            <h2 id="apply-h" className="t-h1">{t("form.title")}</h2>
            <p className="apply__lead">{t("form.lead")}</p>
            <ApplyForm key={role ?? "none"} initialRole={isVolunteerRole(role) ? role : undefined} />
          </div>
        </div>
      </section>
    </>
  );
}
