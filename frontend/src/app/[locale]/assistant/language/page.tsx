import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Coach } from "@/components/language/Coach";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.language" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/assistant/language") };
}

export default async function LanguageCoachPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("assistant.language");
  const ta = await getTranslations("assistant");
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/assistant">{ta("back")}</Link>} />
      <div className="daylight">
        <div className="l-container pr-wrap">
          <Coach />
          <p className="pr-credit">
            <Link href="/language" className="text-link">
              {t("toLanguage")}
            </Link>
          </p>
        </div>
      </div>
    </>
  );
}
