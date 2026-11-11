"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";

export function RequestMentorButton({ mentorId }: { mentorId: number }) {
  const t = useTranslations("mentorship.request");
  const te = useTranslations("errors");
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);
  const [needsProfile, setNeedsProfile] = useState(false);
  const id = useId();

  if (state === "sent") return <span className="c-badge c-badge--community" role="status">{t("sent")}</span>;
  if (!open) return <button type="button" className="c-btn c-btn--sm" onClick={() => setOpen(true)}>{t("open")}</button>;

  return (
    <form style={{ width: "100%" }} onSubmit={async (e) => {
      e.preventDefault();
      setState("sending");
      setError(null);
      try {
        await api("/mentorship/requests", { method: "POST", json: { mentor_id: mentorId, message } });
        setState("sent");
      } catch (err) {
        setState("idle");
        if (err instanceof ApiError && err.code === "mentee_profile_required") setNeedsProfile(true);
        setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
      }
    }}>
      <label htmlFor={id} className="c-label">{t("messageLabel")}</label>
      <textarea id={id} className="c-textarea" style={{ minHeight: 96, marginTop: 8 }} value={message}
        onChange={(e) => setMessage(e.target.value)} placeholder={t("placeholder")} maxLength={1000} required />
      {error ? (
        <p className="c-error" role="alert">
          {error} {needsProfile ? <Link className="c-link" href="/mentorship/apply?role=mentee">{t("createProfile")}</Link> : null}
        </p>
      ) : null}
      <div className="reply-form__actions">
        <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={() => setOpen(false)}>{t("cancel")}</button>
        <button type="submit" className="c-btn c-btn--sm" disabled={state === "sending" || !message.trim()}>{t("send")}</button>
      </div>
    </form>
  );
}
