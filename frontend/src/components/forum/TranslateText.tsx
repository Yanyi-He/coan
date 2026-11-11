"use client";

import { useLocale, useTranslations } from "next-intl";
import { type ReactNode, useState } from "react";

import { api } from "@/lib/api";
import { Markdown } from "@/lib/markdown";

/**
 * Member content stays in the language it was written in. When it differs from the
 * reader's language we offer an on-demand machine translation (cached server-side).
 */
export function TranslateText({ text, language, children }: { text: string; language: string; children: ReactNode }) {
  const locale = useLocale();
  const t = useTranslations("common");
  const [translated, setTranslated] = useState<string | null>(null);
  const [showing, setShowing] = useState(false);
  const [status, setStatus] = useState<"idle" | "loading" | "unavailable">("idle");

  if (language === locale) return <>{children}</>;

  async function toggle() {
    if (showing) return setShowing(false);
    if (translated) return setShowing(true);
    setStatus("loading");
    try {
      const res = await api<{ text: string; available?: boolean }>("/translate", {
        method: "POST",
        json: { text, target: locale },
      });
      if (res.available === false) return setStatus("unavailable");
      setTranslated(res.text);
      setShowing(true);
      setStatus("idle");
    } catch {
      setStatus("unavailable");
    }
  }

  return (
    <>
      {showing && translated ? (
        <div className="prose">
          <Markdown text={translated} />
        </div>
      ) : (
        children
      )}
      <p className="t-meta" style={{ marginTop: 8 }}>
        <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={toggle} disabled={status === "loading"}>
          {status === "loading" ? t("translating") : showing ? t("showOriginal") : t("translate")}
        </button>
        {status === "unavailable" ? <span role="status"> {t("translationUnavailable")}</span> : null}
      </p>
    </>
  );
}
