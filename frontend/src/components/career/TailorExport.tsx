"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { api, download } from "@/lib/api";
import type { ReviewDetail } from "@/lib/career";
import { ApiError } from "@/lib/errors";

type Kind = "pdf" | "docx";
interface Readback { text: string; recovered: number; in_order: boolean; missing: string[] }

/** The finished version: files made on request, what a hiring system reads in them, and a rating. */
export function TailorExport({ review, onChange }: { review: ReviewDetail; onChange: () => void }) {
  const t = useTranslations("assistant.career.tailor.final");
  const te = useTranslations("errors");
  const final = review.result.final!;
  const [busy, setBusy] = useState<Kind | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [read, setRead] = useState<Readback | null>(null);
  const percent = (v: number) => `${Math.round(v * 100)}%`;
  const explain = (err: unknown) => setFailure(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));

  async function save(kind: Kind) {
    setBusy(kind);
    setFailure(null);
    try {
      await download(`/career/reviews/${review.id}/export/${kind}`, `Resume.${kind}`);
    } catch (err) {
      explain(err);
    } finally {
      setBusy(null);
    }
  }

  async function open(shown: boolean) {
    if (!shown || read) return;
    try {
      setRead(await api<Readback>(`/career/reviews/${review.id}/readback`));
    } catch (err) {
      explain(err);
    }
  }

  return (
    <div className="cr-final">
      <section className="cr-panel" aria-labelledby="cr-final-h">
        <h2 id="cr-final-h" className="cr-h2">{t("title")}</h2>
        <dl className="cr-final__facts">
          <div><dt>{t("changed")}</dt><dd>{final.accepted + final.edited}</dd></div>
          <div><dt>{t("keywords")}</dt><dd>{percent(final.ats.overall)}</dd></div>
          <div><dt>{t("pages")}</dt><dd>{final.pages}</dd></div>
        </dl>
        {failure ? <p className="c-notice c-notice--error" role="alert">{failure}</p> : null}
        <div className="cr-actions">
          <button type="button" className="c-btn c-btn--action c-btn--lg" disabled={busy !== null} onClick={() => save("pdf")}>{busy === "pdf" ? t("preparing") : t("pdf")}</button>
          <button type="button" className="c-btn c-btn--secondary c-btn--lg" disabled={busy !== null} onClick={() => save("docx")}>{busy === "docx" ? t("preparing") : t("docx")}</button>
          <button type="button" className="c-btn c-btn--quiet" onClick={onChange}>{t("change")}</button>
        </div>
      </section>

      <details className="cr-more" onToggle={(e) => open(e.currentTarget.open)}>
        <summary>{t("read")}</summary>
        {read ? (
          <>
            <p className="cr-hint">{read.missing.length || !read.in_order ? t("readLoss", { count: read.missing.length }) : t("readOk")}</p>
            <pre className="cr-readback" lang="en" tabIndex={0}>{read.text}</pre>
          </>
        ) : <p className="cr-hint">{t("preparing")}</p>}
      </details>

      <Rating review={review} />
    </div>
  );
}

function Rating({ review }: { review: ReviewDetail }) {
  const t = useTranslations("assistant.career.tailor.final");
  const te = useTranslations("errors");
  const [rating, setRating] = useState<number | null>(review.rating);
  const [comment, setComment] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "sent" | "failed">("idle");

  async function send(event: FormEvent) {
    event.preventDefault();
    if (!rating) return;
    setState("busy");
    try {
      await api(`/career/reviews/${review.id}/feedback`, { method: "POST", json: { rating, comment } });
      setState("sent");
    } catch {
      setState("failed");
    }
  }

  if (state === "sent") return <p className="c-notice c-notice--success" role="status">{t("thanks")}</p>;
  return (
    <form className="cr-rate" onSubmit={send}>
      <fieldset>
        <legend className="cr-h3">{t("rate")}</legend>
        <div className="c-options">
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n} className="c-option">
              <input type="radio" name="rating" checked={rating === n} onChange={() => setRating(n)} aria-label={t("rateValue", { value: n })} />
              <span aria-hidden="true">{n}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {rating ? (
        <>
          <label className="c-label" htmlFor="cr-comment">{t("comment")}</label>
          <textarea id="cr-comment" className="c-textarea cr-lines" rows={2} maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
          {state === "failed" ? <p className="c-notice c-notice--error" role="alert">{te("generic")}</p> : null}
          <button type="submit" className="c-btn c-btn--secondary" disabled={state === "busy"}>{t("send")}</button>
        </>
      ) : null}
    </form>
  );
}
