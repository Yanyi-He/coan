import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { MatchesBoard } from "@/components/mentorship/MatchesBoard";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("mentorship.board");
  return { title: t("title"), robots: { index: false } };
}

export default async function MatchesPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tm] = await Promise.all([getTranslations("mentorship.board"), getTranslations("mentorship")]);
  return (
    <>
      <PageHead title={t("title")} lead={t("lead")} crumbs={<Link href="/mentorship">{tm("title")}</Link>}
        actions={<Link className="c-btn c-btn--secondary" href="/mentorship/apply?role=mentee">{t("editProfile")}</Link>} />
      <div className="l-container l-section--tight">
        <MatchesBoard />
      </div>
    </>
  );
}
