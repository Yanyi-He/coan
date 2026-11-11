"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { api } from "@/lib/api";

const REASONS = ["spam", "harassment", "misinformation", "privacy", "off_topic", "other"] as const;

export function ReportButton({ target }: { target: { post?: number; comment?: number } }) {
  const t = useTranslations("forum.report");
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState(false);
  const [reason, setReason] = useState<(typeof REASONS)[number]>("spam");
  const selectId = useId();

  if (done) return <span className="t-meta" role="status">{t("thanks")}</span>;
  if (!open) {
    return (
      <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => setOpen(true)}>
        {t("open")}
      </button>
    );
  }
  return (
    <form className="l-cluster" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api("/forum/reports", { method: "POST", json: { ...target, reason } });
      } finally {
        setDone(true); // duplicates are acknowledged the same way
      }
    }}>
      <label className="u-visually-hidden" htmlFor={selectId}>{t("reason")}</label>
      <select id={selectId} className="c-select" style={{ width: "auto", minHeight: 36 }} value={reason}
        onChange={(e) => setReason(e.target.value as (typeof REASONS)[number])}>
        {REASONS.map((r) => <option key={r} value={r}>{t(`reasons.${r}`)}</option>)}
      </select>
      <button type="submit" className="c-btn c-btn--sm">{t("submit")}</button>
      <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => setOpen(false)}>{t("cancel")}</button>
    </form>
  );
}
