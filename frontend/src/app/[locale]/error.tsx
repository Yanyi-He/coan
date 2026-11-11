"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useTranslations("errors.page");
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div className="l-container l-section">
      <h1 className="t-h1">{t("title")}</h1>
      <p className="t-lead" style={{ margin: "12px 0 28px" }}>{t("body")}</p>
      <button type="button" className="c-btn" onClick={reset}>{t("retry")}</button>
      {error.digest ? <p className="t-meta" style={{ marginTop: 16 }}>{t("reference", { id: error.digest })}</p> : null}
    </div>
  );
}
