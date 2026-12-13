import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import {
  AvatarSettings,
  CloseAccount,
  DataSettings,
  PasswordSettings,
  ProfileSettings,
} from "@/components/account/SettingsForms";
import type { Me } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "account.settings" });
  return { title: t("title"), robots: { index: false } };
}

export default async function SettingsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, me] = await Promise.all([getTranslations("account.settings"), backend<Me>("/me")]);
  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1" style={{ marginBottom: 32 }}>{t("title")}</h1>
      <AccountNav />
      <div className="with-aside">
        <div className="l-stack" style={{ ["--stack" as string]: "24px" }}>
          <ProfileSettings me={me} />
          <DataSettings />
          <CloseAccount />
        </div>
        <div className="l-stack" style={{ ["--stack" as string]: "24px" }}>
          <AvatarSettings me={me} />
          <PasswordSettings />
          <p className="t-meta">{t("pointsNote")}</p>
        </div>
      </div>
    </div>
  );
}
