import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("language");
  return { title: t("title"), description: t("description") };
}

export default async function LanguagePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("language");
  return (
    <>
      <PageHead title={t("title")} />
      <div className="l-container l-section">
        <LoadState title={t("comingSoon")} />
      </div>
    </>
  );
}
