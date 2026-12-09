"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { PageHead } from "@/components/ui/PageHead";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useTranslations("errors.page");
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <>
      <PageHead title={t("title")} />
      <section className="l-container l-section">
        <p className="t-lead" style={{ margin: "0 0 28px", maxWidth: "60ch" }}>{t("body")}</p>
        <button type="button" className="c-btn c-btn--primary" onClick={reset}>{t("retry")}</button>
        {error.digest ? <p className="t-meta" style={{ marginTop: 16 }}>{t("reference", { id: error.digest })}</p> : null}
      </section>
    </>
  );
}
