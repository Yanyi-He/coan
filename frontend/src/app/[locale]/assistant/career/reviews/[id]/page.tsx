import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ReviewRun } from "@/components/career/ReviewRun";
import { PageHead } from "@/components/ui/PageHead";
import { Link, redirect } from "@/i18n/navigation";
import type { ReviewDetail } from "@/lib/career";
import { backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.career" });
  return { title: t("reviewTitle"), robots: { index: false } };
}

export default async function ReviewPage({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  if (!/^[0-9a-f-]{36}$/.test(id)) notFound();
  const session = await getSession();
  if (!session) redirect({ href: `/login?next=/assistant/career/reviews/${id}`, locale });
  const [t, tc, review] = await Promise.all([
    getTranslations("assistant.career"),
    getTranslations("common"),
    backendOrNull<ReviewDetail>(`/career/reviews/${id}`),
  ]);
  if (!review) notFound();

  // A review is written in the interface language it was started from; it isn't translated
  const written = review.lang === "zh" ? "zh" : "en";
  if (written !== locale) {
    const language = tc(`languageNames.${written}`);
    return (
      <>
        <PageHead title={t("reviewTitle")} crumbs={<Link href="/assistant/career">{t("title")}</Link>} />
        <section className="cr-page">
          <div className="l-container c-empty">
            <h2 className="t-h3">{t("otherLanguage.title", { language })}</h2>
            <p className="t-meta">{t("otherLanguage.body")}</p>
            <div className="c-empty__actions">
              <Link className="c-btn c-btn--primary" href={`/assistant/career/reviews/${id}`} locale={written}>
                {t("otherLanguage.switch", { language })}
              </Link>
            </div>
          </div>
        </section>
      </>
    );
  }

  return (
    <>
      <PageHead
        title={review.job_title || t("reviewTitle")}
        crumbs={<Link href="/assistant/career">{t("title")}</Link>}
      />
      <section className="cr-page">
        <div className="l-container">
          <ReviewRun initial={review} />
        </div>
      </section>
    </>
  );
}
