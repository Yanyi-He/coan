import { cookies } from "next/headers";
import Link from "next/link";

import { LOCALE_COOKIE } from "@/i18n/routing";
import en from "../../messages/en.json";
import zh from "../../messages/zh.json";

import "@/styles/tokens.css";
import "@/styles/base.css";
import "@/styles/components.css";

/** Requests that never matched a locale (e.g. /foo.php): one language, the visitor's saved choice or English. */
export default async function GlobalNotFound() {
  const locale = (await cookies()).get(LOCALE_COOKIE)?.value === "zh" ? "zh" : "en";
  const t = (locale === "zh" ? zh : en).errors.notFound;
  return (
    <html lang={locale === "zh" ? "zh-CN" : "en"}>
      <body>
        <main className="l-container l-section">
          <h1 className="t-h1">{t.title}</h1>
          <p className="t-lead" style={{ marginTop: 16 }}>{t.body}</p>
          <p style={{ marginTop: 24 }}>
            <Link className="c-btn c-btn--primary" href={`/${locale}`}>{t.home}</Link>
          </p>
        </main>
      </body>
    </html>
  );
}
