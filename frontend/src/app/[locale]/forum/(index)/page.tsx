import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { type FeedParams, ForumFeed } from "@/components/forum/ForumFeed";
import { PageHead } from "@/components/ui/PageHead";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "forum" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/forum") };
}

export default async function ForumPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<FeedParams>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tb] = await Promise.all([getTranslations("forum"), getTranslations("bands.forum")]);
  return (
    <>
      <PageHead title={t("title")} />
      <ForumFeed params={await searchParams} />
      <PhotoBand photo="notebook-coffee" locale={locale} title={tb("title")} cta={{ href: "/forum/submit", label: tb("cta") }} />
    </>
  );
}
