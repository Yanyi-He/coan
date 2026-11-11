"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { formatNumber } from "@/lib/format";
import type { ProductDetail, Redemption } from "@/lib/types";
import { useRefreshSession, useSession } from "@/lib/useSession";

export function RedeemPanel({ product }: { product: ProductDetail }) {
  const t = useTranslations("shop.redeem");
  const te = useTranslations("errors");
  const locale = useLocale();
  const router = useRouter();
  const { user } = useSession();
  const refreshSession = useRefreshSession();
  const [qty, setQty] = useState(1);
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [order, setOrder] = useState<Redemption | null>(null);
  const [error, setError] = useState<string | null>(null);
  // One key per checkout attempt: double clicks and retries can never create two orders.
  const idempotencyKey = useRef(crypto.randomUUID());

  const balance = user?.points?.balance ?? 0;
  const maxQty = Math.min(5, product.stock, product.per_user_limit ?? 5);
  const total = product.points_price * qty;

  if (order) {
    return (
      <div className="c-notice c-notice--success l-stack" role="status">
        <p><strong>{t("successTitle", { number: order.order_number })}</strong></p>
        <p>{t(`fulfillment.${product.fulfillment}`)}</p>
        <Link className="c-link" href="/account/orders">{t("viewOrders")}</Link>
      </div>
    );
  }
  if (!user) {
    return <Link className="c-btn c-btn--primary c-btn--lg c-btn--block" href={`/login?next=/shop/${product.slug}`}>{t("signIn")}</Link>;
  }
  if (!product.in_stock) return <p className="c-notice">{t("soldOut")}</p>;

  async function redeem() {
    setBusy(true);
    setError(null);
    try {
      const res = await api<Redemption>("/shop/redemptions", {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey.current },
        json: { product: product.slug, quantity: qty, ...(product.fulfillment === "shipping" ? { shipping: { address } } : {}) },
      });
      setOrder(res);
      refreshSession();
      router.refresh();
    } catch (err) {
      idempotencyKey.current = crypto.randomUUID();
      setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="redeem-panel">
      <div className="l-cluster" style={{ justifyContent: "space-between" }}>
        <span className="c-label">{t("quantity")}</span>
        <div className="qty">
          <button type="button" aria-label={t("less")} onClick={() => setQty((q) => Math.max(1, q - 1))}>−</button>
          <output aria-live="polite">{qty}</output>
          <button type="button" aria-label={t("more")} onClick={() => setQty((q) => Math.min(maxQty, q + 1))}>+</button>
        </div>
      </div>
      {product.fulfillment === "shipping" ? (
        <div className="c-field">
          <label className="c-label" htmlFor="ship-address">{t("address")}</label>
          <textarea id="ship-address" className="c-textarea" style={{ minHeight: 88 }} value={address}
            onChange={(e) => setAddress(e.target.value)} autoComplete="street-address" />
        </div>
      ) : null}
      <div className="l-cluster" style={{ justifyContent: "space-between" }}>
        <span>{t("total")}</span>
        <span className="price" style={{ fontSize: "1.25rem" }}>{formatNumber(total, locale)} <small>{t("points")}</small></span>
      </div>
      <p className="t-meta">{t("balanceAfter", { n: formatNumber(Math.max(0, balance - total), locale) })}</p>
      {error ? <p className="c-notice c-notice--error" role="alert">{error}</p> : null}
      <button type="button" className="c-btn c-btn--primary c-btn--lg c-btn--block" onClick={redeem}
        disabled={busy || balance < total || (product.fulfillment === "shipping" && !address.trim())}>
        {busy ? t("working") : balance < total ? t("notEnough", { n: formatNumber(total - balance, locale) }) : t("submit")}
      </button>
    </div>
  );
}
