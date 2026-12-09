import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.language" });
  return { title: t("title"), description: t("description") };
}

/** Language coach, before it opens: the practice loop as a line drawing, and the way to /language. */
export default async function LanguageCoachPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ta] = await Promise.all([getTranslations("assistant.language"), getTranslations("assistant")]);
  const flow = t.raw("flow") as string[];
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/assistant">{ta("back")}</Link>} />
      <div className="night" data-tone="dark">
        <div className="l-container showcase">
          <ol className="flow-line">
            {flow.map((step) => <li key={step}>{step}</li>)}
          </ol>
          <div className="showcase__cta">
            <span className="showcase__status">{t("status")}</span>
            <Link className="c-btn c-btn--primary" href="/language">{t("toLanguage")}</Link>
          </div>
        </div>
      </div>
    </>
  );
}
