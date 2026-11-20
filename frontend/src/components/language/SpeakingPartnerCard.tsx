"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link, usePathname } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { SpeakingRequest, SpeakingSlots } from "@/lib/language";
import { useRefreshSession, useSession } from "@/lib/useSession";

const LEVELS = ["beginner", "intermediate", "advanced"] as const;

function nextMonday(week: string): string {
  const d = new Date(`${week}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 7);
  return d.toISOString();
}

/**
 * Practise with a local: this week's remaining slots and the price, and one of five states —
 * signed out, can apply, week full, already applied (with cancel), or not enough points.
 * Applying sends an Idempotency-Key so a double click can't spend twice.
 */
export function SpeakingPartnerCard({ initial }: { initial: SpeakingSlots }) {
  const t = useTranslations("language.speaking");
  const te = useTranslations("errors");
  const locale = useLocale();
  const pathname = usePathname();
  const { user, loading } = useSession();
  const refreshSession = useRefreshSession();
  const [slots, setSlots] = useState(initial);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [invalid, setInvalid] = useState<Record<string, boolean>>({});
  const key = useRef<string>("");
  // The session is known only in the browser; render the action after mount so the server
  // and the first client render agree.
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const balance = user?.points?.balance ?? 0;
  const mine: SpeakingRequest | null = slots.mine;
  const short = user && !mine ? Math.max(0, slots.price - balance) : 0;

  const message = (err: unknown) => {
    const code = err instanceof ApiError ? err.code : "network";
    return te.has(`codes.${code}`) ? te(`codes.${code}`) : te("generic");
  };

  const reload = async () => {
    setSlots(await api<SpeakingSlots>("/language/speaking/slots"));
    await refreshSession();
  };

  const submit = async (form: HTMLFormElement) => {
    const data = new FormData(form);
    const body = {
      topic: String(data.get("topic") ?? "").trim(),
      level: String(data.get("level") ?? ""),
      availability: String(data.get("availability") ?? "").trim(),
    };
    const bad = { topic: body.topic.length < 2, availability: body.availability.length < 2 };
    setInvalid(bad);
    if (bad.topic || bad.availability) return;
    setBusy(true);
    setError(null);
    try {
      await api("/language/speaking/requests", { method: "POST", json: body, headers: { "Idempotency-Key": key.current } });
      setOpen(false);
      setNotice(t("form.done"));
      await reload();
    } catch (err) {
      setError(message(err));
      await reload().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    if (!mine || !window.confirm(t("confirmCancel"))) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/language/speaking/requests/${mine.id}`, { method: "DELETE" });
      setNotice(t("cancelled"));
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  const startForm = () => {
    key.current = crypto.randomUUID();
    setNotice(null);
    setOpen(true);
  };

  let action: React.ReactNode;
  if (!mounted || loading) action = null;
  else if (!user) {
    action = <Link className="c-btn c-btn--action" href={`/login?next=${encodeURIComponent(`${pathname}#speaking`)}`}>{t("login")}</Link>;
  } else if (mine) {
    action = (
      <div className="speak__mine">
        <p className="speak__status" role="status">
          {mine.status === "matched" ? t("status.matched", { name: mine.partner_name }) : t(`status.${mine.status === "completed" ? "completed" : "requested"}`)}
          {mine.scheduled_for ? ` · ${formatDate(mine.scheduled_for, locale, { hour: "numeric", minute: "2-digit" })}` : null}
        </p>
        {mine.status === "requested" ? (
          <button type="button" className="c-btn c-btn--secondary c-btn--sm" disabled={busy} onClick={cancel}>{t("cancel")}</button>
        ) : null}
      </div>
    );
  } else if (slots.remaining <= 0) {
    action = (
      <p className="speak__status">
        {t("full")} · {t("reopens", { date: formatDate(nextMonday(slots.week), locale) })}
      </p>
    );
  } else if (short > 0) {
    action = (
      <div className="speak__mine">
        <button type="button" className="c-btn c-btn--action" disabled aria-describedby="speak-short">{t("apply")}</button>
        <p id="speak-short" className="speak__status">{t("short", { n: short })} · <Link href="/shop#earn">{t("earn")}</Link></p>
      </div>
    );
  } else if (!open) {
    action = <button type="button" className="c-btn c-btn--action" onClick={startForm}>{t("apply")}</button>;
  }

  return (
    <div className="speak">
      <p className="speak__facts">
        <span>{t("remaining", { remaining: slots.remaining, capacity: slots.capacity })}</span>
        <span>{t("price", { n: slots.price })}</span>
      </p>
      {notice ? <p className="c-notice c-notice--success" role="status">{notice}</p> : null}
      {error ? <p className="c-notice c-notice--error" role="alert">{error}</p> : null}
      {action}
      {open && user && !mine ? (
        <form className="speak__form" noValidate onSubmit={(e) => { e.preventDefault(); void submit(e.currentTarget); }}>
          <div className="c-field">
            <label className="c-label" htmlFor="sp-topic">{t("form.topic")}</label>
            <input id="sp-topic" name="topic" className="c-input" maxLength={200} required aria-describedby="sp-topic-help"
              aria-invalid={invalid.topic || undefined} />
            <p className="c-help" id="sp-topic-help">{t("form.topicHint")}</p>
            {invalid.topic ? <p className="c-error" role="alert">{t("form.invalid")}</p> : null}
          </div>
          <fieldset className="c-fieldset">
            <legend className="c-label">{t("form.level")}</legend>
            <div className="choice-list">
              {LEVELS.map((l) => (
                <label key={l} className="choice">
                  <input type="radio" name="level" value={l} defaultChecked={l === "intermediate"} />
                  <span>{t(`form.levels.${l}`)}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="c-field">
            <label className="c-label" htmlFor="sp-when">{t("form.availability")}</label>
            <input id="sp-when" name="availability" className="c-input" maxLength={300} required aria-describedby="sp-when-help"
              aria-invalid={invalid.availability || undefined} />
            <p className="c-help" id="sp-when-help">{t("form.availabilityHint")}</p>
            {invalid.availability ? <p className="c-error" role="alert">{t("form.invalid")}</p> : null}
          </div>
          <p className="speak__confirm">{t("form.confirm", { n: slots.price })}</p>
          <div className="speak__form-actions">
            <button type="submit" className="c-btn c-btn--action" disabled={busy} aria-busy={busy}>
              {busy ? t("form.sending") : t("form.submit", { n: slots.price })}
            </button>
            <button type="button" className="c-btn c-btn--quiet" onClick={() => setOpen(false)}>{t("form.close")}</button>
          </div>
        </form>
      ) : null}
    </div>
  );
}
