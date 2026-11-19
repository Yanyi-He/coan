import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { type FeedParams, ForumFeed } from "@/components/forum/ForumFeed";
import { PageHead } from "@/components/ui/PageHead";
import { PhotoBand } from "@/components/ui/PhotoBand";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("forum");
  return { title: t("title"), description: t("lead") };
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
      <PageHead title={t("title")} lead={t("lead")} />
      <ForumFeed params={await searchParams} />
      <PhotoBand photo="notebook-coffee" locale={locale} title={tb("title")} cta={{ href: "/forum/submit", label: tb("cta") }} />
    </>
  );
}
