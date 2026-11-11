"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import type { EventDetail, Registration, RegistrationStatus } from "@/lib/types";
import { useRefreshSession } from "@/lib/useSession";

export function RegisterPanel({ event, signedIn }: { event: EventDetail; signedIn: boolean }) {
  const t = useTranslations("events.register");
  const te = useTranslations("errors");
  const router = useRouter();
  const refreshSession = useRefreshSession();
  const [status, setStatus] = useState<RegistrationStatus | null>(event.my_status);
  const [position, setPosition] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closed = event.status !== "published" || new Date(event.starts_at) < new Date();

  async function run(method: "POST" | "DELETE") {
    setBusy(true);
    setError(null);
    try {
      const reg = await api<Registration>(`/events/${event.slug}/register`, { method });
      setStatus(reg.status === "cancelled" ? null : reg.status);
      setPosition(reg.waitlist_position);
      refreshSession();
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    } finally {
      setBusy(false);
    }
  }

  if (!signedIn) {
    return (
      <div className="l-stack">
        <p>{t("signInPrompt")}</p>
        <Link className="c-btn c-btn--primary c-btn--lg c-btn--block" href={`/login?next=/events/${event.slug}`}>
          {t("signIn")}
        </Link>
      </div>
    );
  }
  if (closed) return <p className="c-notice">{t("closed")}</p>;

  return (
    <div className="l-stack" aria-live="polite">
      {status === "confirmed" ? (
        <p className="c-notice c-notice--success">{event.origin === "official" ? t("confirmedEmail") : t("confirmed")}</p>
      ) : status === "waitlisted" ? (
        <p className="c-notice c-notice--warning">{position ? t("waitlistedAt", { n: position }) : t("waitlisted")}</p>
      ) : status === "pending_payment" ? (
        <p className="c-notice c-notice--warning">{t("pendingPayment")}</p>
      ) : null}
      {error ? <p className="c-notice c-notice--error" role="alert">{error}</p> : null}
      {status ? (
        <>
          {status === "confirmed" ? <Link className="c-btn c-btn--block" href="/account/events">{t("ticket")}</Link> : null}
          <button type="button" className="c-btn c-btn--secondary c-btn--block" disabled={busy} onClick={() => run("DELETE")}>
            {busy ? t("working") : t("cancel")}
          </button>
        </>
      ) : (
        <button type="button" className="c-btn c-btn--primary c-btn--lg c-btn--block"
          disabled={busy || (event.spots_left === 0 && !event.waitlist_enabled)} onClick={() => run("POST")}>
          {busy ? t("working") : event.spots_left > 0 ? t("register") : event.waitlist_enabled ? t("joinWaitlist") : t("full")}
        </button>
      )}
      <p className="t-meta">{t("pointsNote")}</p>
    </div>
  );
}
