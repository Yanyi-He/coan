import "@/styles/tokens.css";
import "@/styles/base.css";
import "@/styles/components.css";
import "@/styles/chrome.css";
import "@/styles/pages.css";
import "@/styles/home.css";
import "@/styles/editorial.css";
import "@/styles/mentorship.css";
import "@/styles/community.css";
import "@/styles/interaction.css";
import "@/styles/glass.css";

import type { Metadata, Viewport } from "next";
import { Albert_Sans, Noto_Sans_SC, Noto_Serif_SC } from "next/font/google";
import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";

import { Intro } from "@/components/home/Intro";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Providers } from "@/components/Providers";
import { PointerGlow } from "@/components/ui/PointerGlow";
import { isLocale, locales } from "@/i18n/routing";

// Albert Sans: a geometric grotesk close to Hempel's house face, used at regular weight
// for large headlines. Chinese falls through to Noto Sans SC (or PingFang on Apple).
const albert = Albert_Sans({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700"],
  variable: "--font-albert",
  display: "swap",
});

// Chinese display type: Noto Serif SC (Source Han Serif) for large headings, so titles and
// body text no longer share one face. Latin headings stay in Albert Sans.
const notoSerifSC = Noto_Serif_SC({
  weight: ["500", "600", "700"],
  variable: "--font-noto-serif-sc",
  display: "swap",
  preload: false,
});

const notoSansSC = Noto_Sans_SC({
  weight: ["300", "400", "500", "600"],
  variable: "--font-noto-sc",
  display: "swap",
  preload: false,
});

export function generateStaticParams() {
  return locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  const base = process.env.SITE_URL ?? "http://localhost:3000";
  return {
    metadataBase: new URL(base),
    title: { default: t("title"), template: `%s · COAN` },
    description: t("description"),
    alternates: { languages: { "zh-CN": "/zh", en: "/en" } },
    openGraph: { siteName: "COAN", locale: locale === "zh" ? "zh_CN" : "en_CA", type: "website" },
  };
}

export const viewport: Viewport = { themeColor: "#9b3139", width: "device-width", initialScale: 1 };

export default async function LocaleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  setRequestLocale(locale);
  const [messages, t] = await Promise.all([getMessages(), getTranslations("nav")]);

  return (
    // suppressHydrationWarning: the intro script may add a class to <html> before hydration.
    <html
      lang={locale === "zh" ? "zh-CN" : "en-CA"}
      className={`${albert.variable} ${notoSansSC.variable} ${notoSerifSC.variable}`}
      suppressHydrationWarning
    >
      <body>
        {/* First in <body>: the home intro must cover the page before anything streams in. */}
        <Intro />
        <a className="skip-link" href="#main">
          {t("skip")}
        </a>
        <NextIntlClientProvider locale={locale} messages={messages}>
          <Providers>
            <SiteHeader />
            <main id="main">{children}</main>
            <SiteFooter />
            <PointerGlow />
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
