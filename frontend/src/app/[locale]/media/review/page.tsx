import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { CreatorStudio } from "@/components/media/CreatorStudio";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { Link, redirect } from "@/i18n/navigation";
import { getSession } from "@/server/session";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("media");
  return { title: t("reviewTitle"), robots: { index: false } };
}

export default async function ReviewPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, session] = await Promise.all([getTranslations("media"), getSession()]);
  if (!session) redirect({ href: "/login?next=/media/review", locale });
  return (
    <>
      <PageHead title={t("reviewTitle")} crumbs={<Link href="/media">{t("title")}</Link>} />
      {session!.user.is_moderator
        ? <CreatorStudio ownerId={session!.user.id} review />
        : <div className="l-container"><LoadState title={t("moderatorsOnly")} /></div>}
    </>
  );
}
