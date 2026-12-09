import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { NotificationList } from "@/components/account/NotificationList";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "notifications" });
  return { title: t("title"), robots: { index: false } };
}

export default async function NotificationsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("notifications");
  return (
    <div className="l-container l-section--tight" style={{ maxWidth: 880 }}>
      <h1 className="t-h1" style={{ marginBottom: 24 }}>{t("title")}</h1>
      <NotificationList />
    </div>
  );
}
