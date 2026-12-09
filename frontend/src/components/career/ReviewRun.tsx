"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { REVIEWERS, type ReviewDetail, STAGES, isActive } from "@/lib/career";

import { ReviewReport } from "./ReviewReport";

const POLL_MS = 2500;

/** One review: live progress while it runs, the fit question when it pauses, then the report. */
export function ReviewRun({ initial }: { initial: ReviewDetail }) {
  const t = useTranslations("assistant.career.run");
  const format = useFormatter();
  const router = useRouter();
  const [review, setReview] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const active = isActive(review.status);

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    const timer = window.setInterval(async () => {
      try {
        const next = await api<ReviewDetail>(`/career/reviews/${review.id}`);
        if (!stopped) setReview(next);
      } catch {
        /* keep the last state; the next tick retries */
      }
    }, POLL_MS);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [active, review.id]);

  async function continueAnyway() {
    setBusy(true);
    try {
      setReview(await api<ReviewDetail>(`/career/reviews/${review.id}/continue`, { method: "POST" }));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    await api(`/career/reviews/${review.id}`, { method: "DELETE" }).catch(() => null);
    router.push("/assistant/career");
  }

  const done = new Set(review.stages.filter((s) => s.done).map((s) => s.name));
  const current = STAGES.find((s) => !done.has(s));

  return (
    <div className="cr-run">
      {review.is_sample ? <p className="cr-sample" role="note">{t("sample")}</p> : null}

      {review.status !== "succeeded" ? (
        <section className="cr-progress" aria-labelledby="cr-progress-h" aria-live="polite" aria-busy={active}>
          <h2 id="cr-progress-h" className="cr-h2">{t(`status.${review.status}`)}</h2>
          <ol className="cr-stages">
            {STAGES.map((name) => {
              const state = done.has(name) ? "done" : active && name === current ? "now" : "todo";
              return (
                <li key={name} className={`cr-stage cr-stage--${state}`}>
                  <span className="cr-stage__dot" aria-hidden="true" />
                  <span>{t(`stages.${name}`)}</span>
                  <span className="u-visually-hidden">{t(`stageState.${state}`)}</span>
                </li>
              );
            })}
          </ol>
          {active && current === "panel" ? (
            <ul className="cr-seats" aria-label={t("seats")}>
              {REVIEWERS.map((role) => (
                <li key={role} className={review.progress.reviewers_done.includes(role) ? "is-done" : undefined}>
                  {t(`roles.${role}`)}
                </li>
              ))}
            </ul>
          ) : null}
          {active ? <p className="cr-hint">{t("wait")}</p> : null}
        </section>
      ) : null}

      {review.status === "awaiting_user" && review.awaiting.reason === "far_fit" ? (
        <section className="cr-panel cr-far" aria-labelledby="cr-far-h">
          <h2 id="cr-far-h" className="cr-h2">{t("far.title")}</h2>
          <p>{t("far.body", { covered: review.awaiting.fit?.must_covered ?? 0, total: review.awaiting.fit?.must_total ?? 0 })}</p>
          <ul className="cr-list">
            {(review.awaiting.fit?.missing_must ?? []).map((id) => {
              const req = review.result.job?.requirements.find((r) => r.id === id);
              return req ? <li key={id}>{req.text}</li> : null;
            })}
          </ul>
          <div className="cr-actions">
            <button type="button" className="c-btn c-btn--action" onClick={continueAnyway} disabled={busy}>{t("far.continue")}</button>
            <Link className="c-btn c-btn--secondary" href="/employment/jobs">{t("far.otherJob")}</Link>
          </div>
        </section>
      ) : null}

      {review.status === "failed" ? (
        <section className="cr-panel" role="alert">
          <h2 className="cr-h2">{t("failed.title")}</h2>
          <p>{t.has(`failed.codes.${review.error_code}`) ? t(`failed.codes.${review.error_code}`) : t("failed.codes.internal_error")}</p>
          <div className="cr-actions">
            <Link className="c-btn c-btn--action" href="/assistant/career">{t("failed.again")}</Link>
          </div>
        </section>
      ) : null}

      {review.status === "succeeded" ? <ReviewReport report={review.result} hiddenText={review.progress.hidden_text} /> : null}

      <footer className="cr-foot">
        <p className="cr-hint">
          {t("expires", { date: format.dateTime(new Date(review.expires_at), { dateStyle: "medium" }) })}
        </p>
        {confirmDelete ? (
          <span className="cr-actions">
            <button type="button" className="c-btn c-btn--secondary" onClick={() => setConfirmDelete(false)}>{t("keep")}</button>
            <button type="button" className="c-btn c-btn--danger" onClick={remove} disabled={busy}>{t("confirmDelete")}</button>
          </span>
        ) : (
          <button type="button" className="c-btn c-btn--quiet" onClick={() => setConfirmDelete(true)} disabled={active}>{t("delete")}</button>
        )}
      </footer>
    </div>
  );
}
