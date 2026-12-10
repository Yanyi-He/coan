import { getLocale, getTranslations } from "next-intl/server";

import { Art } from "@/components/ui/Art";
import { SERVICE_PHOTOS } from "@/content/services";
import { Link } from "@/i18n/navigation";
import { formatNumber } from "@/lib/format";
import type { Product } from "@/lib/types";

/** A white card: the cover on top, then name, price and status. Every card has the same shape. */
export async function ProductCard({ product }: { product: Product; index?: number }) {
  const t = await getTranslations("shop");
  const locale = await getLocale();
  return (
    <Link href={`/shop/${product.slug}`} className="product-card">
      <Art kind={product.category} src={product.cover} photo={SERVICE_PHOTOS[product.slug]} ratio="4 / 3" alt={product.name} />
      <span className="product-card__body">
      <span className="product-card__name">{product.name}</span>
      <span className="product-card__row">
        <span className="price">
          {formatNumber(product.points_price, locale)} <small>{t("points")}</small>
        </span>
        {!product.in_stock ? (
          <span className="c-badge">{t("soldOut")}</span>
        ) : product.badge ? (
          <span className={product.badge === "limited" ? "c-badge c-badge--alert" : "c-badge c-badge--community"}>{t(`badges.${product.badge}`)}</span>
        ) : (
          <span className="t-meta">{t("redeemed", { n: product.redeemed_count })}</span>
        )}
      </span>
      </span>
    </Link>
  );
}
