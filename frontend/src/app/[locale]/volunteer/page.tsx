import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { LogoEngraving } from "@/components/brand/Logo";
import { ArrowDot } from "@/components/ui/Cta";
import { PageHead } from "@/components/ui/PageHead";
import { Photo } from "@/components/ui/Photo";
import { ApplyForm } from "@/components/volunteer/ApplyForm";
import { Link } from "@/i18n/navigation";
import { CARD_ROLES, ROLE_PHOTOS, isVolunteerRole } from "@/lib/volunteer";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "volunteer" });
  return { title: t("title"), description: t("description") };
}

/**
 * Volunteer recruitment. Three glass role cards stand on a lake-blue band whose contour lines
 * and light the glass frosts; the band's light follows the card under the pointer. Below, on a
 * pale field, how it works runs down the left beside the application form on a white glass sheet.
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
      <PageHead title={t("title")} />
      <section className="vol-band lake-field" data-tone="dark" aria-labelledby="vol-h">
        <LogoEngraving className="lake-field__lines" />
        <div className="l-container vol-band__inner">
          <h2 id="vol-h" className="join-band__title">
            {t("titleLight")}<b>{t("titleBold")}</b>
          </h2>
          <ul className="role-grid">
            {CARD_ROLES.map((r) => (
              <li key={r} className="role-card glass glass--dark glass--lift" id={`role-${r}`}>
                <div className="role-card__media">
                  <Photo id={ROLE_PHOTOS[r]} sizes="(max-width: 860px) 92vw, 400px" className="role-card__img" />
                </div>
                <div className="role-card__body">
                  <h2>{t(`roles.${r}.title`)}</h2>
                  <p className="role-card__other" lang={locale === "zh" ? "en" : "zh-CN"}>
                    {t(`roles.${r}.other`)}
                  </p>
                  <p className="role-card__desc">{t(`roles.${r}.body`)}</p>
                  <p className="role-card__tags">
                    <span>{t("tags.volunteer")}</span>
                    {r === "web_developer" ? <span>{t("tags.leadInPlace")}</span> : null}
                  </p>
                </div>
                <Link className="role-card__go" href={`/volunteer?role=${r}#apply`}>
                  {t("apply")}
                  <ArrowDot />
                </Link>
              </li>
            ))}
          </ul>
          <p className="vol-band__note">{t("note")}</p>
        </div>
      </section>

      <section id="apply" className="daylight apply-field" aria-labelledby="apply-h">
        <div className="l-container apply-layout">
          <div className="apply-intro">
            <h2 id="apply-h" className="t-h1">{t("form.title")}</h2>
            <p className="apply__lead">{t("form.lead")}</p>
            <h3 className="apply-intro__how">{t("how.label")}</h3>
            <ol className="step-rail step-rail--down">
              {steps.map((s, i) => (
                <li key={s.title}>
                  <span className="step-rail__node" aria-hidden="true">{i + 1}</span>
                  <h4>{s.title}</h4>
                  <p>{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
          <div className="apply-sheet glass glass--light">
            <ApplyForm key={role ?? "none"} initialRole={isVolunteerRole(role) ? role : undefined} />
          </div>
        </div>
      </section>
    </>
  );
}
