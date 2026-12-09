import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import { Inbox } from "@/components/messages/Inbox";
import { getSession } from "@/server/session";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "messages" });
  return { title: t("title"), robots: { index: false } };
}

export default async function MessagesPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, session] = await Promise.all([getTranslations("messages"), getSession()]);
  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1" style={{ marginBottom: 32 }}>{t("title")}</h1>
      <AccountNav />
      <Inbox activeId={null} viewerId={session?.user.id ?? 0} />
    </div>
  );
}
