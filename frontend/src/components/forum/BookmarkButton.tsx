"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { api } from "@/lib/api";

export function BookmarkButton({ postId, saved }: { postId: number; saved: boolean }) {
  const t = useTranslations("forum");
  const [isSaved, setSaved] = useState(saved);
  return (
    <button type="button" className="c-btn c-btn--quiet c-btn--sm" aria-pressed={isSaved}
      onClick={async () => {
        setSaved((s) => !s);
        try {
          const res = await api<{ saved: boolean }>(`/forum/posts/${postId}/bookmark`, { method: "POST" });
          setSaved(res.saved);
        } catch {
          setSaved(isSaved);
        }
      }}>
      <Icon name="bookmark" size={16} /> {isSaved ? t("saved") : t("save")}
    </button>
  );
}
