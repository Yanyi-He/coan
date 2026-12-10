import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AssistantChat } from "@/components/assistant/AssistantChat";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/assistant/settlement") };
}

export default async function AssistantPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ q?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [{ q }, session] = await Promise.all([searchParams, getSession()]);
  const t = await getTranslations("assistant");
  const ta = await getTranslations("assistant");
  return <><PageHead title={t("title")} crumbs={<Link href="/assistant">{ta("back")}</Link>} /><AssistantChat signedIn={Boolean(session)} initialQuery={q?.slice(0, 500)} /></>;
}
