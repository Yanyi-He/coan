"use client";

import { useTranslations } from "next-intl";

// A client component, like not-found.tsx: loading boundaries receive no params, and a server component
// here would make next-intl read the locale from the request headers, which turns every page under
// [locale] into a per-request render. The layout's NextIntlClientProvider holds the message.
export default function Loading() {
  const t = useTranslations("common");
  return (
    <div className="l-container l-section" role="status" aria-busy="true">
      <span className="u-visually-hidden">{t("loading")}</span>
      <div className="c-skeleton" style={{ height: 48, width: "40%" }} />
      <div className="c-skeleton" style={{ height: 20, width: "60%", marginTop: 16 }} />
      <div className="c-skeleton" style={{ height: 240, marginTop: 40 }} />
    </div>
  );
}
