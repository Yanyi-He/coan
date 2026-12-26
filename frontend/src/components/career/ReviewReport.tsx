import { useFormatter, useTranslations } from "next-intl";
import type { ReactNode } from "react";

import type { Bucket, ReviewReport as Report } from "@/lib/career";

const SEVERITY_ORDER = { high: 0, medium: 1, low: 2 } as const;
const JOB_BANK_ADVICE = "https://www.jobbank.gc.ca/findajob/resources/write-good-resume";
const ATS_PARTS = ["keyword_match", "skills_coverage", "title_match", "section_completeness", "date_consistency"] as const;

function Meter({ value, label }: { value: number; label: string }) {
  return (
    <span className="cr-meter" role="img" aria-label={label}>
      {[1, 2, 3, 4, 5].map((n) => <span key={n} className={n <= value ? "is-on" : undefined} />)}
    </span>
  );
}

/**
 * The finished review: fit, requirements, the panel, the chair's plan, and the code checks.
 * `ask` replaces the chair's questions with a form that answers them, while a rewrite can be started.
 */
export function ReviewReport({
  report,
  hiddenText,
  ask,
}: {
  report: Report;
  hiddenText: boolean;
  ask?: (plan: NonNullable<Report["plan"]>, where: (target: string) => ReactNode) => ReactNode;
}) {
  const t = useTranslations("assistant.career.report");
  const format = useFormatter();
  const bullets = report.resume?.bullets ?? {};
  const where = (target: string) =>
    bullets[target] ?? (target === "document" ? t("wholeDocument") : t.has(`sections.${target}`) ? t(`sections.${target}`) : target);
  const fit = report.fit;
  const ats = report.panel?.ats;
  const plan = report.plan;
  const personal = report.resume?.personal ?? [];

  return (
    <div className="cr-report">
      <section className="cr-verdict" aria-labelledby="cr-verdict-h">
        <div className="cr-verdict__facts">
          {fit ? (
            <p className={`cr-fit cr-fit--${fit.verdict}`}>
              <span className="cr-fit__label">{t(`fit.${fit.verdict}`)}</span>
              <span className="cr-fit__data">{t("mustCovered", { covered: fit.must_covered, total: fit.must_total })}</span>
            </p>
          ) : null}
          {ats ? (
            <p className="cr-stat">
              <span className="cr-stat__value">{Math.round(ats.overall * 100)}%</span>
              <span className="cr-stat__label">{t("atsScore")}</span>
            </p>
          ) : null}
        </div>
        <h2 id="cr-verdict-h" className="u-visually-hidden">{t("verdict")}</h2>
        {plan ? <p className="cr-verdict__summary">{plan.summary}</p> : null}
        {hiddenText ? <p className="c-notice c-notice--warning">{t("hiddenText")}</p> : null}
        {personal.length ? (
          <p className="c-notice c-notice--warning">
            {t.rich("personal", {
              details: format.list(personal.map((kind) => t(`personalKinds.${kind}`))),
              link: (text) => <a href={JOB_BANK_ADVICE} target="_blank" rel="noreferrer">{text}</a>,
            })}
          </p>
        ) : null}
      </section>

      {plan && plan.items.length ? (
        <section className="cr-section" aria-labelledby="cr-plan-h">
          <h2 id="cr-plan-h" className="cr-h2">{t("plan")}</h2>
          <ol className="cr-plan">
            {plan.items.map((item) => (
              <li key={item.id} className="cr-plan__item">
                <span className="cr-plan__action">{t(`actions.${item.action}`)}</span>
                <blockquote className="cr-quote" lang="en">{where(item.target)}</blockquote>
                <p>{item.rationale}</p>
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {plan && ask ? ask(plan, where) : null}
      {plan && !ask && (plan.attest_requests.length || plan.metric_requests.length) ? (
        <section className="cr-section" aria-labelledby="cr-ask-h">
          <h2 id="cr-ask-h" className="cr-h2">{t("questions")}</h2>
          <ul className="cr-questions">
            {plan.attest_requests.map((q) => <li key={q.id}>{q.question}</li>)}
            {plan.metric_requests.map((q) => (
              <li key={q.id}>{q.question}<span className="cr-questions__about" lang="en">{where(q.target)}</span></li>
            ))}
          </ul>
        </section>
      ) : null}

      {report.job ? (
        <section className="cr-section" aria-labelledby="cr-req-h">
          <h2 id="cr-req-h" className="cr-h2">{t("requirements")}</h2>
          <table className="cr-table">
            <thead>
              <tr><th scope="col">{t("requirement")}</th><th scope="col">{t("kind")}</th><th scope="col">{t("yourResume")}</th></tr>
            </thead>
            <tbody>
              {report.job.requirements.map((r) => (
                <tr key={r.id}>
                  <td>
                    <span className="cr-table__text">{r.text}</span>
                    <span className="cr-table__quote" lang="en">{r.quote}</span>
                  </td>
                  <td>{t(`kinds.${r.kind}`)}</td>
                  <td><Badge bucket={r.bucket} label={r.bucket ? t(`buckets.${r.bucket}`) : "—"} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {report.panel ? (
        <section className="cr-section" aria-labelledby="cr-panel-h">
          <h2 id="cr-panel-h" className="cr-h2">{t("panel")}</h2>
          <div className="cr-reviews">
            {report.panel.reviews.map((review) => (
              <article key={review.role} className="cr-review" aria-labelledby={`cr-role-${review.role}`}>
                <h3 id={`cr-role-${review.role}`} className="cr-h3">{t(`roles.${review.role}`)}</h3>
                {review.would_interview ? <p className="cr-review__interview">{t(`interview.${review.would_interview}`)}</p> : null}
                <dl className="cr-scores">
                  {review.scores.map((s) => (
                    <div key={s.dimension} className="cr-score">
                      <dt>
                        {t.has(`dimensions.${s.dimension}`) ? t(`dimensions.${s.dimension}`) : s.dimension}
                        {s.spread >= 2 ? <span className="cr-split">{t("split")}</span> : null}
                      </dt>
                      <dd>
                        <Meter value={s.value} label={t("level", { value: s.value })} />
                        <p>{s.rationale}</p>
                      </dd>
                    </div>
                  ))}
                </dl>
                {review.findings.length ? (
                  <ul className="cr-findings">
                    {[...review.findings].sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]).map((f) => (
                      <li key={f.id} className={`cr-finding cr-finding--${f.severity}`}>
                        <span className="cr-finding__sev">{t(`severity.${f.severity}`)}</span>
                        <p>{f.issue}</p>
                        <p className="cr-finding__fix">{f.suggestion}</p>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {ats ? (
        <section className="cr-section cr-checks" aria-labelledby="cr-checks-h">
          <h2 id="cr-checks-h" className="cr-h2">{t("checks")}</h2>
          <div className="cr-checks__grid">
            <div>
              <h3 className="cr-h3">{t("ats")}</h3>
              <dl className="cr-bars">
                {ATS_PARTS.map((part) => {
                  const v = ats[part];
                  return (
                    <div key={part} className="cr-bar">
                      <dt>{t(`atsParts.${part}`)}</dt>
                      <dd>
                        {v === null ? <span className="cr-hint">{t("notApplicable")}</span> : (
                          <>
                            <span className="cr-bar__track" aria-hidden="true"><span style={{ width: `${Math.round(v * 100)}%` }} /></span>
                            <span className="cr-bar__value">{Math.round(v * 100)}%</span>
                          </>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
              {ats.missing_keywords.length ? (
                <>
                  <h4 className="cr-h4">{t("missingKeywords")}</h4>
                  <ul className="cr-chips" lang="en">{ats.missing_keywords.map((k) => <li key={k}>{k}</li>)}</ul>
                </>
              ) : null}
            </div>
            <div>
              <h3 className="cr-h3">{t("writing")}</h3>
              {report.panel?.writing.findings.length ? (
                <ul className="cr-writing">
                  {report.panel.writing.findings.slice(0, 12).map((w) => (
                    <li key={`${w.path}-${w.rule}`}>
                      <span className={w.level === "hard" ? "cr-tag cr-tag--hard" : "cr-tag"}>{t(`rules.${w.rule}`)}</span>
                      <span className="cr-writing__excerpt" lang="en">{w.excerpt}</span>
                    </li>
                  ))}
                </ul>
              ) : <p>{t("writingClean")}</p>}
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}

function Badge({ bucket, label }: { bucket: Bucket | null; label: string }) {
  return <span className={`cr-bucket cr-bucket--${bucket ?? "none"}`}>{label}</span>;
}
