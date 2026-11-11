import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import { Inbox } from "@/components/messages/Inbox";
import { getSession } from "@/server/session";

export default async function ConversationPage({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const [t, session] = await Promise.all([getTranslations("messages"), getSession()]);
  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1" style={{ marginBottom: 32 }}>{t("title")}</h1>
      <AccountNav />
      <Inbox activeId={Number(id) || null} viewerId={session?.user.id ?? 0} />
    </div>
  );
}
