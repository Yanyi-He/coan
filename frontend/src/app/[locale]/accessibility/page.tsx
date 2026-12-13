import type { Metadata } from "next";
import { setRequestLocale } from "next-intl/server";

import { LegalPage } from "@/components/legal/LegalPage";
import { ACCESSIBILITY } from "@/content/legal";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  return { title: ACCESSIBILITY.title[locale === "zh" ? "zh" : "en"], alternates: alternates(locale, "/accessibility") };
}

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <LegalPage doc={ACCESSIBILITY} locale={locale} />;
}
