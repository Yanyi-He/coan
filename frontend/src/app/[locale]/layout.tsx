// Chinese faces are self-hosted from Fontsource (OFL-1.1). next/font/google fails the build
// whenever Google Fonts answers with extensionless `/l/font?kit=` URLs for these families.
import "@fontsource/noto-serif-sc/500.css";
import "@fontsource/noto-serif-sc/600.css";
import "@fontsource/noto-serif-sc/700.css";
import "@fontsource/noto-sans-sc/300.css";
import "@fontsource/noto-sans-sc/400.css";
import "@fontsource/noto-sans-sc/500.css";
import "@fontsource/noto-sans-sc/600.css";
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
import "@/styles/career.css";
import "@/styles/practice.css";
import "@/styles/demo.css";
import "@/styles/concierge.css";

import type { Metadata, Viewport } from "next";
import { Albert_Sans } from "next/font/google";
import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";

import { ChatLauncher } from "@/components/concierge/ChatLauncher";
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

// Both locales are prerendered at build time, so the build sorts every page: static (no request data),
// ISR (cached backend reads, e.g. the home page every 60 s) or rendered per request (session, query
// string, uncached reads). Images are built without a backend, so ISR pages start from an
// "unavailable" snapshot; deploy.sh requests them once after each release so the first regeneration
// happens before visitors arrive (docs/DESIGN.md §2.2).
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
    // hreflang alternates are set per page (lib/alternates.ts): a layout-wide value would point every page at the home pages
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
      className={albert.variable}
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
            <ChatLauncher />
            <PointerGlow />
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
