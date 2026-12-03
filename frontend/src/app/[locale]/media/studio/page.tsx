import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { CreatorStudio } from "@/components/media/CreatorStudio";
import { PageHead } from "@/components/ui/PageHead";
import { Link, redirect } from "@/i18n/navigation";
import { getSession } from "@/server/session";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("media");
  return { title: t("studioTitle"), robots: { index: false } };
}

export default async function StudioPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, session] = await Promise.all([getTranslations("media"), getSession()]);
  if (!session) redirect({ href: "/login?next=/media/studio", locale });
  return (
    <>
      <PageHead title={t("studioTitle")} crumbs={<Link href="/media">{t("title")}</Link>} />
      <CreatorStudio ownerId={session!.user.id} />
    </>
  );
}
