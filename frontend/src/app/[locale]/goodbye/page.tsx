import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "goodbye" });
  return { title: t("title"), robots: { index: false } };
}

/** Where a member lands after closing their account (server/actions/account.ts). */
export default async function GoodbyePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("goodbye");
  return (
    <div className="l-container l-section">
      <div className="c-card c-card--pad l-stack" style={{ maxWidth: 560, margin: "0 auto" }}>
        <h1 className="t-h2">{t("title")}</h1>
        <p>{t("body")}</p>
        <p>
          <Link className="c-link-arrow" href="/">
            {t("home")}
          </Link>
        </p>
      </div>
    </div>
  );
}
