import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ReviewPanelDiagram } from "@/components/employment/ReviewPanelDiagram";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { JobDetail } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("assistant.career");
  return { title: t("title"), description: t("description") };
}

/**
 * Career advisor, before it opens: how the review panel works, and a sample review clearly
 * marked as a sample. `?job=` shows which posting the member came from.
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
  const [{ job: jobId }, t, ta] = await Promise.all([
    searchParams, getTranslations("assistant.career"), getTranslations("assistant"),
  ]);
  const job = jobId && /^\d+$/.test(jobId)
    ? await backend<JobDetail>(`/jobs/${jobId}`, { auth: false, revalidate: 300 }).catch(() => null)
    : null;
  const steps = t.raw("steps") as string[];
  const sample = t.raw("sample") as { before: string; after: string; why: string }[];

  return (
    <>
      <PageHead title={t("title")} lead={t("description")} crumbs={<Link href="/assistant">{ta("back")}</Link>} />
      <div className="night" data-tone="dark">
        <div className="l-container showcase">
          {job ? <p className="showcase__job">{t("forJob", { title: job.title, company: job.company })}</p> : null}
          <ReviewPanelDiagram />
          <div className="showcase__cta">
            <button type="button" className="c-btn c-btn--action" disabled aria-describedby="career-status">{t("start")}</button>
            <span id="career-status" className="showcase__status">{t("status")}</span>
          </div>
        </div>
      </div>
      <div className="daylight">
        <div className="l-container showcase">
          <ol className="step-rail" aria-label={t("title")}>
            {steps.map((s, i) => (
              <li key={s}><span className="step-rail__node" aria-hidden="true">{i + 1}</span><h4>{s}</h4></li>
            ))}
          </ol>
          <article className="sample glass glass--light" aria-labelledby="sample-h" style={{ marginTop: 40 }}>
            <div className="sample__head">
              <h2 id="sample-h" className="t-h3">{t("sampleTitle")}</h2>
              <span className="sample__badge">{t("sampleBadge")} / Sample</span>
            </div>
            {sample.map((item) => (
              <dl key={item.before} className="sample__item">
                <div className="sample__row"><dt>{t("before")}</dt><dd lang="en">{item.before}</dd></div>
                <div className="sample__row sample__row--after"><dt>{t("after")}</dt><dd lang="en">{item.after}</dd></div>
                <div className="sample__row"><dt>{t("why")}</dt><dd>{item.why}</dd></div>
              </dl>
            ))}
            <p className="sample__question">{t("sampleQuestion")}</p>
          </article>
        </div>
      </div>
    </>
  );
}
