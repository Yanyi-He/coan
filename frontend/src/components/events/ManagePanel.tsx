"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import type { UserSummary } from "@/lib/types";

interface Attendee {
  id: number;
  user: UserSummary;
  email: string;
  status: string;
  checked_in_at: string | null;
}

/** Organizer tools: attendee list, check-in by ticket code, and (for staff) endorsement. */
export function ManagePanel({ slug, canApprove }: { slug: string; canApprove: boolean }) {
  const t = useTranslations("events.manage");
  const router = useRouter();
  const [code, setCode] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const attendees = useQuery({
    queryKey: ["attendees", slug],
    queryFn: () => api<{ results: Attendee[] }>(`/events/${slug}/attendees`),
  });

  async function checkIn(e: FormEvent) {
    e.preventDefault();
    try {
      const a = await api<Attendee>("/events/checkin", { method: "POST", json: { token: code.trim() } });
      setMessage({ ok: true, text: t("checkedIn", { name: a.user.display_name || a.user.username }) });
      setCode("");
      void attendees.refetch();
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : t("failed") });
    }
  }

  const list = attendees.data?.results ?? [];
  const present = list.filter((a) => a.checked_in_at).length;

  return (
    <section className="c-card c-card--pad l-stack" aria-labelledby="manage-h">
      <h2 id="manage-h" className="t-h4">{t("title")}</h2>
      {canApprove ? (
        <button type="button" className="c-btn c-btn--block" onClick={async () => {
          await api(`/events/${slug}/approve`, { method: "POST" });
          router.refresh();
        }}>
          {t("approve")}
        </button>
      ) : null}
      <form className="l-cluster" onSubmit={checkIn}>
        <label htmlFor="checkin-code" className="u-visually-hidden">{t("code")}</label>
        <input id="checkin-code" className="c-input" style={{ flex: 1 }} value={code} onChange={(e) => setCode(e.target.value)}
          placeholder={t("code")} autoComplete="off" />
        <button className="c-btn" type="submit" disabled={!code.trim()}>{t("checkIn")}</button>
      </form>
      {message ? <p className={message.ok ? "c-notice c-notice--success" : "c-notice c-notice--error"} role="status">{message.text}</p> : null}
      <p className="t-meta">{t("summary", { total: list.length, present })}</p>
      <ul className="ledger">
        {list.map((a) => (
          <li key={a.id}>
            <span>{a.user.display_name || a.user.username} <span className="t-meta">{a.email}</span></span>
            <span className={a.checked_in_at ? "plus" : "t-meta"}>{a.checked_in_at ? t("present") : t(`status.${a.status}`)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
