"use client";

import Image from "next/image";
import { useFormatter, useTranslations } from "next-intl";
import { type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { api, download } from "@/lib/api";
import { REVIEWERS, type ReviewDetail, STAGES, isActive } from "@/lib/career";
import { ApiError } from "@/lib/errors";

import { ReviewReport } from "./ReviewReport";
import { TailorDecide } from "./TailorDecide";
import { TailorExport } from "./TailorExport";
import { TailorStart } from "./TailorStart";

const POLL_MS = 2500;

const POSES = {
  think: { src: "/images/coan/assistant/think.webp", width: 210, height: 320 },
  run: { src: "/images/coan/assistant/run.webp", width: 274, height: 320 },
  serve: { src: "/images/coan/assistant/serve.webp", width: 284, height: 320 },
} as const;

/** The assistant's state, drawn: waiting for a worker, working, done. The heading says it in words. */
function Beaver({ pose }: { pose: keyof typeof POSES }) {
  const { src, width, height } = POSES[pose];
  return <Image className="cr-state__art" src={src} alt="" width={width} height={height} sizes="96px" />;
}

/** The stages of the rewrite; "decide" is the member's own. */
const TAILOR_STAGES = ["select", "rewrite", "decide"] as const;

/**
 * One review: live progress while it runs, the fit question when it pauses, then the report. From there the
 * member can ask for a rewritten version, decide on its changes and export it; the report stays one tab away.
 */
export function ReviewRun({ initial }: { initial: ReviewDetail }) {
  const t = useTranslations("assistant.career.run");
  const format = useFormatter();
  const router = useRouter();
  const [review, setReview] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [editing, setEditing] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const te = useTranslations("errors");
  const active = isActive(review.status);
  // "Your review is ready" is news only to someone who watched it run, not on every later visit
  const [watched] = useState(isActive(initial.status));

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

  async function attempt(action: () => Promise<void>) {
    setBusy(true);
    setFailure(null);
    try {
      await action();
    } catch (err) {
      setFailure(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    } finally {
      setBusy(false);
    }
  }

  const continueAnyway = () =>
    attempt(async () => setReview(await api<ReviewDetail>(`/career/reviews/${review.id}/continue`, { method: "POST" })));
  const saveReport = () => attempt(() => download(`/career/reviews/${review.id}/export/report`, "resume-review.pdf"));

  function start(next: ReviewDetail) {
    setReview(next);
    window.scrollTo({ top: 0 });
  }

  async function remove() {
    setBusy(true);
    await api(`/career/reviews/${review.id}`, { method: "DELETE" }).catch(() => null);
    router.push("/assistant/career");
  }

  const tailoring = review.phase === "tailor";
  const { tailored, final } = review.result;
  // The report is complete once the first part has finished, whatever the second part is doing
  const reported = review.status === "succeeded" || tailoring;

  const done = new Set(review.stages.filter((s) => s.done).map((s) => s.name));
  const current = STAGES.find((s) => !done.has(s));

  return (
    <div className="cr-run">
      {review.is_sample ? <p className="cr-sample" role="note">{t("sample")}</p> : null}

      {!reported ? (
        <section className="cr-progress" aria-labelledby="cr-progress-h" aria-live="polite" aria-busy={active}>
          <div className="cr-state">
            {active ? <Beaver pose={review.status === "queued" ? "think" : "run"} /> : null}
            <h2 id="cr-progress-h" className="cr-h2">{t(`status.${review.status}`)}</h2>
          </div>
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

      {tailoring && active ? <TailorProgress review={review} /> : null}

      {review.status === "succeeded" && watched && !tailoring ? (
        <p className="cr-state cr-state--ready" role="status">
          <Beaver pose="serve" />
          <span>{t("ready")}</span>
        </p>
      ) : null}
      {reported && tailored ? (
        <Tabs
          tailored={
            final && !editing ? (
              <TailorExport review={review} onChange={() => setEditing(true)} />
            ) : (
              <TailorDecide
                review={review}
                onSaved={(next) => {
                  // New warnings about the member's own wording are shown beside those lines before moving on
                  const notes = JSON.stringify(next.result.final?.warnings ?? []);
                  setEditing(notes !== "[]" && notes !== JSON.stringify(final?.warnings ?? []));
                  setReview(next);
                }}
              />
            )
          }
          report={<ReviewReport report={review.result} hiddenText={review.progress.hidden_text} />}
        />
      ) : null}
      {reported && !tailored ? (
        <ReviewReport
          report={review.result}
          hiddenText={review.progress.hidden_text}
          ask={
            review.tailoring.available
              ? (plan, where) => <TailorStart review={review} plan={plan} where={where} onStart={start} />
              : undefined
          }
        />
      ) : null}

      {failure ? <p className="c-notice c-notice--error" role="alert">{failure}</p> : null}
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
          <span className="cr-actions">
            {reported && !active ? (
              <button type="button" className="c-btn c-btn--secondary" onClick={saveReport} disabled={busy}>{t("saveReport")}</button>
            ) : null}
            <button type="button" className="c-btn c-btn--quiet" onClick={() => setConfirmDelete(true)} disabled={active}>{t("delete")}</button>
          </span>
        )}
      </footer>
    </div>
  );
}

function TailorProgress({ review }: { review: ReviewDetail }) {
  const t = useTranslations("assistant.career.tailor.progress");
  const tr = useTranslations("assistant.career.run");
  const current = review.tailoring.selected ? "rewrite" : "select";
  const round = Math.min(review.tailoring.rounds_done + 1, review.tailoring.max_rounds);
  return (
    <section className="cr-progress" aria-labelledby="cr-rewriting-h" aria-live="polite" aria-busy>
      <div className="cr-state">
        <Beaver pose={review.status === "queued" ? "think" : "run"} />
        <h2 id="cr-rewriting-h" className="cr-h2">{review.status === "queued" ? tr("status.queued") : t("title")}</h2>
      </div>
      <ol className="cr-stages cr-stages--three">
        {TAILOR_STAGES.map((name) => {
          const state = name === current ? "now" : name === "select" ? "done" : "todo";
          return (
            <li key={name} className={`cr-stage cr-stage--${state}`}>
              <span className="cr-stage__dot" aria-hidden="true" />
              <span>{t(`stages.${name}`)}</span>
              <span className="u-visually-hidden">{tr(`stageState.${state}`)}</span>
            </li>
          );
        })}
      </ol>
      <p className="cr-hint">{current === "rewrite" ? t("round", { round, max: review.tailoring.max_rounds }) : tr("wait")}</p>
    </section>
  );
}

const TABS = ["tailored", "report"] as const;

function Tabs(panels: Record<(typeof TABS)[number], ReactNode>) {
  const t = useTranslations("assistant.career.tailor.tabs");
  const [tab, setTab] = useState<(typeof TABS)[number]>("tailored");
  const buttons = useRef<Partial<Record<(typeof TABS)[number], HTMLButtonElement | null>>>({});
  const onKey = (event: KeyboardEvent) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const next = tab === "tailored" ? "report" : "tailored";
    setTab(next);
    buttons.current[next]?.focus();
  };
  return (
    <div className="cr-tabs">
      <div className="cr-tabs__list" role="tablist" aria-label={t("label")} onKeyDown={onKey}>
        {TABS.map((name) => (
          <button
            key={name}
            ref={(el) => {
              buttons.current[name] = el;
            }}
            type="button"
            role="tab"
            id={`cr-tab-${name}`}
            aria-selected={tab === name}
            aria-controls={`cr-tabpanel-${name}`}
            tabIndex={tab === name ? 0 : -1}
            onClick={() => setTab(name)}
          >
            {t(name)}
          </button>
        ))}
      </div>
      {/* Both stay mounted, so that choices made in one are still there after reading the other */}
      {TABS.map((name) => (
        <div key={name} role="tabpanel" id={`cr-tabpanel-${name}`} aria-labelledby={`cr-tab-${name}`} hidden={tab !== name}>
          {panels[name]}
        </div>
      ))}
    </div>
  );
}
