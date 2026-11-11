"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";

export function MessageButton({ username }: { username: string }) {
  const t = useTranslations("messages");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <button type="button" className="c-btn" disabled={busy} onClick={async () => {
      setBusy(true);
      try {
        const { id } = await api<{ id: number }>("/messages/conversations", { method: "POST", json: { username } });
        router.push(`/messages/${id}`);
      } finally {
        setBusy(false);
      }
    }}>
      <Icon name="chat" size={16} /> {t("message")}
    </button>
  );
}
