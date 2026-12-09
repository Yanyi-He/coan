import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { DonationForm } from "@/components/shop/DonationForm";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shop.donate" });
  return { title: t("title") };
}

export default async function DonatePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ts] = await Promise.all([getTranslations("shop.donate"), getTranslations("shop")]);
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/shop">{ts("title")}</Link>} />
      <div className="l-container l-section--tight with-aside">
        <DonationForm />
        <aside className="aside-sticky">
          <div className="c-card c-card--pad">
            <h2 className="t-h4">{t("howTitle")}</h2>
            <ol className="prose t-small" style={{ marginTop: 8, paddingLeft: "1.2em" }}>
              {(t.raw("howSteps") as string[]).map((s) => <li key={s}>{s}</li>)}
            </ol>
          </div>
          <div className="c-card c-card--pad">
            <h2 className="t-h4">{t("acceptTitle")}</h2>
            <p className="t-small" style={{ marginTop: 8 }}>{t("acceptBody")}</p>
          </div>
        </aside>
      </div>
    </>
  );
}
