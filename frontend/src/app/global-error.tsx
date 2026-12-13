"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

/**
 * Last-resort error page, used only when the locale layout itself fails (it replaces <html>, so no
 * fonts, styles or translations from the app are available). The language comes from the address,
 * and each language shows only its own text.
 */

const TEXT = {
  en: {
    title: "Something went wrong",
    body: "The page couldn't load. Please try again in a moment.",
    retry: "Try again",
    home: "Home page",
    reference: "Reference",
  },
  zh: {
    title: "页面出了点问题",
    body: "页面没能加载，请稍后再试。",
    retry: "重试",
    home: "首页",
    reference: "错误编号",
  },
} as const;

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  // usePathname works on the server render too, so both renders pick the same language
  const lang = usePathname()?.startsWith("/zh") ? "zh" : "en";
  const t = TEXT[lang];

  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <html lang={lang === "zh" ? "zh-CN" : "en-CA"}>
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          background: "#f2f5f5",
          color: "#14262d",
          fontFamily: 'system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
        }}
      >
        <main style={{ maxWidth: 520, padding: 24 }}>
          <p style={{ margin: "0 0 24px", fontWeight: 600, letterSpacing: "0.04em" }}>COAN</p>
          <h1 style={{ margin: "0 0 12px", fontSize: 32, fontWeight: 400, letterSpacing: "-0.02em" }}>{t.title}</h1>
          <p style={{ margin: "0 0 28px", fontSize: 17, lineHeight: 1.6, color: "#4f6067" }}>{t.body}</p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button
              type="button"
              onClick={reset}
              style={{
                font: "inherit",
                fontWeight: 500,
                padding: "10px 18px",
                border: 0,
                borderRadius: 6,
                background: "#14262d",
                color: "#fff",
                cursor: "pointer",
              }}
            >
              {t.retry}
            </button>
            <a
              href={`/${lang}`}
              style={{
                fontWeight: 500,
                padding: "10px 18px",
                borderRadius: 6,
                border: "1px solid #b7c4c9",
                color: "#14262d",
                textDecoration: "none",
              }}
            >
              {t.home}
            </a>
          </div>
          {error.digest ? (
            <p style={{ marginTop: 24, fontSize: 13, color: "#7f8d92" }}>
              {t.reference}: {error.digest}
            </p>
          ) : null}
        </main>
      </body>
    </html>
  );
}
