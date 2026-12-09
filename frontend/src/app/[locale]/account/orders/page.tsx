import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import { CancelOrderButton } from "@/components/account/CancelOrderButton";
import { Link } from "@/i18n/navigation";
import { formatDate, formatNumber } from "@/lib/format";
import type { Donation, Redemption } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "account.orders" });
  return { title: t("title"), robots: { index: false } };
}

export default async function OrdersPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ts, orders, donations] = await Promise.all([
    getTranslations("account.orders"),
    getTranslations("shop"),
    backend<{ results: Redemption[] }>("/shop/redemptions"),
    backend<{ results: Donation[] }>("/shop/donations"),
  ]);
  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1" style={{ marginBottom: 32 }}>{t("title")}</h1>
      <AccountNav />
      <section aria-labelledby="orders-h">
        <h2 id="orders-h" className="t-h3" style={{ marginBottom: 12 }}>{t("redemptions")}</h2>
        {orders.results.length ? (
          <ul className="ledger">
            {orders.results.map((o) => (
              <li key={o.id}>
                <span>
                  <Link href={`/shop/${o.product.slug}`} style={{ fontWeight: 600 }}>{o.product.name}</Link> × {o.quantity}
                  <span className="t-meta"> · {o.order_number} · {formatDate(o.created_at, locale)}</span>
                </span>
                <span className="l-cluster">
                  <span className="t-num">−{formatNumber(o.points_spent, locale)}</span>
                  <span className="c-badge">{t(`status.${o.status}`)}</span>
                  {o.status === "placed" ? <CancelOrderButton id={o.id} /> : null}
                </span>
              </li>
            ))}
          </ul>
        ) : <p className="t-meta">{t("noOrders")} <Link className="c-link" href="/shop">{ts("title")}</Link></p>}
      </section>
      <section aria-labelledby="donations-h" style={{ marginTop: 48 }}>
        <h2 id="donations-h" className="t-h3" style={{ marginBottom: 12 }}>{t("donations")}</h2>
        {donations.results.length ? (
          <ul className="ledger">
            {donations.results.map((d) => (
              <li key={d.id}>
                <span>{d.title} <span className="t-meta">· {formatDate(d.created_at, locale)}</span></span>
                <span className="l-cluster">
                  {d.points_awarded ? <span className="plus">+{d.points_awarded}</span> : null}
                  <span className="c-badge">{t(`donationStatus.${d.status}`)}</span>
                </span>
              </li>
            ))}
          </ul>
        ) : <p className="t-meta">{t("noDonations")} <Link className="c-link" href="/shop/donate">{ts("donate.cta")}</Link></p>}
      </section>
    </div>
  );
}
