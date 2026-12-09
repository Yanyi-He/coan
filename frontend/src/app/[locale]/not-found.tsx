"use client";

import { useTranslations } from "next-intl";

import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";

// A client component on purpose, like loading.tsx: not-found pages receive no params, so a server
// component here would make next-intl read the locale from the request headers, and Next renders this
// boundary with every page under [locale], turning each into a per-request render. The layout's
// NextIntlClientProvider already holds these messages.
export default function NotFound() {
  const t = useTranslations("errors.notFound");
  return (
    <>
      <PageHead title={t("title")} />
      <section className="l-container l-section">
        <p className="t-lead" style={{ margin: "0 0 28px", maxWidth: "60ch" }}>{t("body")}</p>
        <div className="l-cluster">
          <Link className="c-btn c-btn--primary" href="/">{t("home")}</Link>
          <Link className="c-btn c-btn--secondary" href="/assistant/settlement">{t("ask")}</Link>
        </div>
      </section>
    </>
  );
}
