import type { Metadata } from "next";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { FactList } from "@/components/career/FactList";
import { ReviewForm } from "@/components/career/ReviewForm";
import { ReviewDemo } from "@/components/career/ReviewDemo";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { type Fact, JD_MIN, type ReviewSummary } from "@/lib/career";
import type { JobDetail, Me } from "@/lib/types";
import { backend, backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.career" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/assistant/career") };
}

/**
 * Career advisor: start a résumé review against a job, and see past reviews.
 * `?job=` comes from a job card and fills in the posting.
 */
export default async function CareerAdvisorPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ job?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [{ job: jobId }, t, ta, tc, format, session] = await Promise.all([
    searchParams, getTranslations("assistant.career"), getTranslations("assistant"), getTranslations("common"), getFormatter(), getSession(),
  ]);
  const [job, me, mine, confirmed] = await Promise.all([
    jobId && /^\d+$/.test(jobId)
      ? backend<JobDetail>(`/jobs/${jobId}`, { auth: false, revalidate: 300 }).catch(() => null)
      : null,
    session ? backendOrNull<Me>("/me").catch(() => session.user) : null,
    session ? backend<{ results: ReviewSummary[] }>("/career/reviews").catch(() => null) : null,
    session ? backend<{ results: Fact[] }>("/career/facts").catch(() => null) : null,
  ]);
  const next = `/assistant/career${job ? `?job=${job.id}` : ""}`;
  const facts = t.raw("facts") as { label: string; value: string }[];
  const how = t.raw("how") as string[];

  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/assistant">{ta("back")}</Link>} />
      <section className="cr-start" aria-labelledby="cr-start-h">
        <div className="l-container cr-start__grid">
          <div className="cr-panel">
            <h2 id="cr-start-h" className="cr-h2">{t("startTitle")}</h2>
            {!me ? (
              <div className="cr-gate">
                <p>{t("signIn")}</p>
                <Link className="c-btn c-btn--action c-btn--lg" href={`/login?next=${encodeURIComponent(next)}`}>{t("signInCta")}</Link>
              </div>
            ) : !me.email_verified ? (
              <div className="cr-gate">
                <p>{t("verify")}</p>
                <Link className="c-btn c-btn--secondary" href="/account/settings">{t("verifyCta")}</Link>
              </div>
            ) : (
              <ReviewForm
                job={job ? { id: job.id, title: job.title, titleLang: job.title_lang, company: job.company, hasDescription: job.description_excerpt.length >= JD_MIN } : null}
              />
            )}
          </div>
          <aside className="cr-aside" aria-label={t("howTitle")}>
            <h2 className="cr-h3">{t("howTitle")}</h2>
            <ol className="cr-how">{how.map((step) => <li key={step}>{step}</li>)}</ol>
            <dl className="cr-facts">
              {facts.map((f) => (
                <div key={f.label}><dt>{f.label}</dt><dd>{f.value}</dd></div>
              ))}
            </dl>
          </aside>
        </div>
      </section>

      {mine && mine.results.length ? (
        <section className="cr-history" aria-labelledby="cr-history-h">
          <div className="l-container">
            <h2 id="cr-history-h" className="cr-h2">{t("history")}</h2>
            <ul className="cr-history__list">
              {mine.results.map((r) => (
                <li key={r.id}>
                  <Link href={`/assistant/career/reviews/${r.id}`} className="cr-history__row">
                    <span className="cr-history__title">
                      {r.lang !== locale ? t("otherLanguage.history", { language: tc(`languageNames.${r.lang === "zh" ? "zh" : "en"}`) }) : r.job_title || t("pastedJob")}
                    </span>
                    <span className="cr-history__meta">
                      {format.dateTime(new Date(r.created_at), { dateStyle: "medium" })}
                      {" · "}
                      {r.status === "succeeded" && r.fit ? t(`report.fit.${r.fit}`) : t(`run.status.${r.status}`)}
                      {r.is_sample ? ` · ${t("sampleBadge")}` : ""}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>
      ) : null}

      {confirmed ? <FactList initial={confirmed.results} /> : null}

      <div className="night" data-tone="dark">
        <div className="l-container showcase">
          <h2 className="showcase__title">{t("panelTitle")}</h2>
          <ReviewDemo className="showcase__demo" />
        </div>
      </div>
    </>
  );
}
