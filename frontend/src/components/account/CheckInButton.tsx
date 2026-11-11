"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { useRefreshSession } from "@/lib/useSession";

export function CheckInButton() {
  const t = useTranslations("account.checkin");
  const router = useRouter();
  const refreshSession = useRefreshSession();
  const [result, setResult] = useState<string | null>(null);

  return (
    <div className="l-cluster">
      <button type="button" className="c-btn c-btn--on-dark c-btn--sm" disabled={Boolean(result)} onClick={async () => {
        try {
          const res = await api<{ streak: number; awarded: number }>("/points/checkin", { method: "POST" });
          setResult(t("done", { points: res.awarded, streak: res.streak }));
          refreshSession();
          router.refresh();
        } catch (err) {
          setResult(err instanceof ApiError && err.code === "already_checked_in" ? t("already") : t("failed"));
        }
      }}>
        {t("cta")}
      </button>
      {result ? <span role="status" className="t-small">{result}</span> : null}
    </div>
  );
}
