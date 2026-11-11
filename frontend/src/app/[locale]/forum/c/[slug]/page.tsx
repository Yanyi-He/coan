import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { type FeedParams, ForumFeed } from "@/components/forum/ForumFeed";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { Community } from "@/lib/types";
import { backendOrNull } from "@/server/backend";

async function load(slug: string) {
  return backendOrNull<Community>(`/forum/communities/${encodeURIComponent(slug)}`, { auth: false, revalidate: 300 });
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const community = await load((await params).slug);
  return community ? { title: community.name, description: community.description } : {};
}

export default async function CommunityPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; slug: string }>;
  searchParams: Promise<FeedParams>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const [t, community] = await Promise.all([getTranslations("forum"), load(slug)]);
  if (!community) notFound();
  return (
    <>
      <PageHead
        title={community.name}
        lead={community.description}
        crumbs={<><Link href="/forum">{t("title")}</Link><span aria-hidden="true">/</span><span>{community.name}</span></>}
      />
      <ForumFeed community={slug} params={await searchParams} />
    </>
  );
}
