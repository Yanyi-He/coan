import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { TokenAction } from "@/components/newsletter/TokenAction";
import { PageHead } from "@/components/ui/PageHead";
import { unsubscribeNewsletterAction } from "@/server/actions/newsletter";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "newsletter.unsubscribe" });
  return { title: t("title"), robots: { index: false, follow: false } };
}

/** Opened from the link in a newsletter email; nothing changes until the button is pressed. */
export default async function NewsletterUnsubscribePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ token?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, { token = "" }] = await Promise.all([getTranslations("newsletter.unsubscribe"), searchParams]);
  return (
    <>
      <PageHead title={t("title")} />
      <div className="daylight">
        <div className="l-container newsletter-page">
          <p className="newsletter-page__lead">{t("lead")}</p>
          {token ? (
            <TokenAction token={token.slice(0, 400)} action={unsubscribeNewsletterAction} kind="unsubscribe" />
          ) : (
            <p className="c-notice c-notice--error">{t("invalid")}</p>
          )}
        </div>
      </div>
    </>
  );
}
