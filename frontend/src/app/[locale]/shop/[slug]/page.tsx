import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { RedeemPanel } from "@/components/shop/RedeemPanel";
import { Art } from "@/components/ui/Art";
import { SERVICE_PHOTOS } from "@/content/services";
import { Link } from "@/i18n/navigation";
import { formatNumber } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import type { ProductDetail } from "@/lib/types";
import { backendOrNull } from "@/server/backend";
import { Breadcrumb } from "@/components/ui/Breadcrumb";

const load = (slug: string) => backendOrNull<ProductDetail>(`/shop/products/${encodeURIComponent(slug)}`, { auth: false, revalidate: 30 });

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const product = await load((await params).slug);
  return product ? { title: product.name, description: product.description.slice(0, 160) } : {};
}

export default async function ProductPage({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const [t, product] = await Promise.all([getTranslations("shop"), load(slug)]);
  if (!product) notFound();

  return (
    <div className="l-container l-section--tight">
      <Breadcrumb>
        <Link href="/shop">{t("title")}</Link>
        <span aria-hidden="true">/</span>
        <Link href={`/shop?category=${product.category}`}>{t(`category.${product.category}`)}</Link>
      </Breadcrumb>
      <div className="product-detail">
        <div className="l-stack">
          <Art kind={product.category} src={product.cover} photo={SERVICE_PHOTOS[product.slug]} ratio="1 / 1" alt={product.name} sizes="(max-width: 760px) 92vw, 45vw" />
          {product.gallery.length ? (
            <div className="mini-products">
              {product.gallery.slice(0, 4).map((src) => <Art key={src} kind={product.category} src={src} ratio="1 / 1" />)}
            </div>
          ) : null}
        </div>
        <div className="l-stack" style={{ ["--stack" as string]: "24px" }}>
          <div>
            {product.badge ? <span className="c-badge c-badge--community">{t(`badges.${product.badge}`)}</span> : null}
            <h1 className="t-h2" style={{ marginTop: 12 }}>{product.name}</h1>
            <p className="price" style={{ fontSize: "1.95rem", marginTop: 12 }}>
              {formatNumber(product.points_price, locale)} <small>{t("points")}</small>
            </p>
          </div>
          <div className="prose"><Markdown text={product.description} /></div>
          {product.machine_translated ? <p className="machine-note">{t("machineTranslated")}</p> : null}
          <dl className="facts">
            <div><dt>{t("fulfillmentLabel")}</dt><dd>{t(`fulfillment.${product.fulfillment}`)}</dd></div>
            <div><dt>{t("stockLabel")}</dt><dd>{product.in_stock ? t("inStock", { n: product.stock }) : t("soldOut")}</dd></div>
            {product.per_user_limit ? <div><dt>{t("limitLabel")}</dt><dd>{t("limit", { n: product.per_user_limit })}</dd></div> : null}
            {product.min_level ? <div><dt>{t("levelLabel")}</dt><dd>{t(`levels.${product.min_level}`)}</dd></div> : null}
            {product.donated_by ? <div><dt>{t("donatedBy")}</dt><dd>{product.donated_by.display_name || product.donated_by.username}</dd></div> : null}
          </dl>
          <div className="c-card c-card--pad">
            <RedeemPanel product={product} />
          </div>
        </div>
      </div>
    </div>
  );
}
