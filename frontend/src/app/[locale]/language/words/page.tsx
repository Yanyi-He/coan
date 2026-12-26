import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Vocabulary } from "@/components/language/Vocabulary";
import { WordCredits } from "@/components/language/WordCredits";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "words" });
  return { title: t("title"), description: t("how"), alternates: alternates(locale, "/language/words") };
}

export default async function Words({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("words");
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/language">{t("back")}</Link>} />
      <div className="daylight">
        <div className="l-container pr-wrap">
          <Vocabulary />
          <WordCredits />
        </div>
      </div>
    </>
  );
}
