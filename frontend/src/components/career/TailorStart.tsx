"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, type ReactNode, useState } from "react";

import { api } from "@/lib/api";
import type { ReviewDetail, ReviewReport } from "@/lib/career";
import { ApiError } from "@/lib/errors";

type Plan = NonNullable<ReviewReport["plan"]>;

/** The chair's questions, answered here, and the button that starts the rewrite for this job. */
export function TailorStart({
  review,
  plan,
  where,
  onStart,
}: {
  review: ReviewDetail;
  plan: Plan;
  where: (target: string) => ReactNode;
  onStart: (review: ReviewDetail) => void;
}) {
  const t = useTranslations("assistant.career.tailor.start");
  const te = useTranslations("errors");
  const tf = useTranslations("assistant.career.run.failed.codes");
  const [has, setHas] = useState<Record<string, boolean>>({});
  const [text, setText] = useState<Record<string, string>>({});
  const [allow, setAllow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const asked = plan.attest_requests.length + plan.metric_requests.length > 0;
  const write = (id: string, value: string) => setText((all) => ({ ...all, [id]: value }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailure(null);
    try {
      onStart(
        await api<ReviewDetail>(`/career/reviews/${review.id}/tailor`, {
          method: "POST",
          json: {
            attestations: plan.attest_requests
              .filter((q) => q.id in has)
              .map((q) => ({ id: q.id, has: has[q.id], detail: has[q.id] ? (text[q.id] ?? "").trim() : "" })),
            metrics: plan.metric_requests
              .filter((q) => text[q.id]?.trim())
              .map((q) => ({ id: q.id, text: text[q.id]!.trim() })),
            allow_improvement: allow,
          },
        }),
      );
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.code === "validation_error" && "attestations" in err.fields) setFailure(t("conflict"));
      else if (err instanceof ApiError && te.has(`codes.${err.code}`)) setFailure(te(`codes.${err.code}`));
      else setFailure(te("generic"));
    }
  }

  return (
    <section className="cr-section" aria-labelledby="cr-ask-h">
      <h2 id="cr-ask-h" className="cr-h2">{asked ? t("title") : t("titlePlain")}</h2>
      {review.error_code ? (
        <div className="c-notice c-notice--warning cr-start__retry" role="alert">
          <p>{t("retry")}</p>
          <p>{tf.has(review.error_code) ? tf(review.error_code) : tf("internal_error")}</p>
        </div>
      ) : null}
      <form onSubmit={submit}>
        {asked ? (
          <ul className="cr-questions">
            {plan.attest_requests.map((q) => (
              <li key={q.id}>
                <fieldset className="cr-ask">
                  <legend>{q.question}</legend>
                  <div className="c-options">
                    {([true, false] as const).map((value) => (
                      <label key={String(value)} className="c-option">
                        <input type="radio" name={`has-${q.id}`} checked={has[q.id] === value} onChange={() => setHas((all) => ({ ...all, [q.id]: value }))} />
                        <span>{t(value ? "yes" : "no")}</span>
                      </label>
                    ))}
                  </div>
                  {has[q.id] ? (
                    <input
                      className="c-input"
                      aria-label={t("detail")}
                      placeholder={t("detail")}
                      maxLength={300}
                      value={text[q.id] ?? ""}
                      onChange={(e) => write(q.id, e.target.value)}
                    />
                  ) : null}
                </fieldset>
              </li>
            ))}
            {plan.metric_requests.map((q) => (
              <li key={q.id}>
                <label className="cr-ask" htmlFor={`cr-q-${q.id}`}>
                  <span className="cr-ask__q">{q.question}</span>
                  <span className="cr-questions__about" lang="en">{where(q.target)}</span>
                </label>
                <input
                  id={`cr-q-${q.id}`}
                  className="c-input"
                  placeholder={t("metric")}
                  maxLength={300}
                  value={text[q.id] ?? ""}
                  onChange={(e) => write(q.id, e.target.value)}
                />
              </li>
            ))}
          </ul>
        ) : null}
        {asked ? <p className="cr-hint">{t("note")}</p> : null}
        <label className="cr-consent cr-start__consent">
          <input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} />
          <span>{t("allow")}</span>
        </label>
        {failure ? <p className="c-notice c-notice--error" role="alert">{failure}</p> : null}
        <div className="cr-actions">
          <button type="submit" className="c-btn c-btn--action c-btn--lg" disabled={busy}>{busy ? t("submitting") : t("submit")}</button>
        </div>
      </form>
    </section>
  );
}
