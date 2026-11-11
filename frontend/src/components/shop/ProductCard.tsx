import { getLocale, getTranslations } from "next-intl/server";

import { Art } from "@/components/ui/Art";
import { Link } from "@/i18n/navigation";
import { formatNumber } from "@/lib/format";
import type { Product } from "@/lib/types";

/** Waterfall card: varying art ratios give the Xiaohongshu-style rhythm without random layout. */
const RATIOS = ["4 / 5", "1 / 1", "4 / 3", "3 / 4"];

export async function ProductCard({ product, index }: { product: Product; index: number }) {
  const t = await getTranslations("shop");
  const locale = await getLocale();
  return (
    <Link href={`/shop/${product.slug}`} className="product-card">
      <Art kind={product.category} src={product.cover} ratio={RATIOS[index % RATIOS.length]} alt={product.name} />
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
    </Link>
  );
}
