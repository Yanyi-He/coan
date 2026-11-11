"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { useRefreshSession } from "@/lib/useSession";

export function CancelOrderButton({ id }: { id: number }) {
  const t = useTranslations("account.orders");
  const router = useRouter();
  const refreshSession = useRefreshSession();
  const [busy, setBusy] = useState(false);
  return (
    <button type="button" className="c-btn c-btn--quiet c-btn--sm" disabled={busy} onClick={async () => {
      if (!window.confirm(t("cancelConfirm"))) return;
      setBusy(true);
      try {
        await api(`/shop/redemptions/${id}/cancel`, { method: "POST" });
        refreshSession();
        router.refresh();
      } finally {
        setBusy(false);
      }
    }}>
      {t("cancel")}
    </button>
  );
}
