import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ProductCard } from "@/components/shop/ProductCard";
import { PageHead } from "@/components/ui/PageHead";
import { LoadState } from "@/components/ui/LoadState";
import { RetryButton } from "@/components/ui/RetryButton";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { Link } from "@/i18n/navigation";
import { formatNumber } from "@/lib/format";
import type { Paginated, PointRule, Product } from "@/lib/types";
import { backend } from "@/server/backend";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

// The shop offers volunteer services and items donated by members; it sells nothing COAN has to buy.
const CATEGORIES = ["service", "community_item"] as const;
const SORTS = ["featured", "popular", "newest", "price_asc", "price_desc"] as const;

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shop" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/shop") };
}

export default async function ShopPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ category?: string; sort?: string; affordable?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, session, sp] = await Promise.all([getTranslations("shop"), getSession(), searchParams]);
  const [tc, tb] = await Promise.all([getTranslations("common"), getTranslations("bands.shop")]);
  const balance = session?.user.points?.balance ?? null;
  const query = new URLSearchParams({ page_size: "48" });
  if (CATEGORIES.includes(sp.category as (typeof CATEGORIES)[number])) query.set("category", sp.category!);
  query.set("sort", SORTS.includes(sp.sort as (typeof SORTS)[number]) ? sp.sort! : "featured");
  if (sp.affordable === "1" && balance !== null) query.set("max_points", String(balance));

  const [products, rules] = await Promise.all([
    backend<Paginated<Product>>(`/shop/products?${query}`, { auth: false, revalidate: 60 }).catch(() => null),
    backend<{ rules: PointRule[] }>("/points/rules", { auth: false, revalidate: 3600 }).catch(() => null),
  ]);
  const link = (patch: Record<string, string | undefined>) => {
    const next = new URLSearchParams();
    for (const [k, v] of Object.entries({ category: sp.category, sort: sp.sort, affordable: sp.affordable, ...patch })) if (v) next.set(k, v);
    const s = next.toString();
    return s ? `/shop?${s}` : "/shop";
  };

  return (
    <>
      <PageHead
        title={t("title")}
        lead={t("lead")}
        actions={
          balance !== null ? (
            <div className="balance-card on-dark">
              <span className="t-small">{t("balance")}</span>
              <strong>{formatNumber(balance, locale)}</strong>
              <Link className="c-link" style={{ color: "var(--aurora-300)" }} href="/account">{t("history")}</Link>
            </div>
          ) : (
            <Link className="c-btn c-btn--primary c-btn--lg" href="/register">{t("joinForPoints")}</Link>
          )
        }
      />
      <div className="l-container l-section--tight">
        <div className="toolbar">
          <nav className="c-tabs" aria-label={t("categories")}>
            <Link href={link({ category: undefined })} aria-current={!sp.category ? "page" : undefined}>{t("all")}</Link>
            {CATEGORIES.map((c) => (
              <Link key={c} href={link({ category: c })} aria-current={sp.category === c ? "page" : undefined}>{t(`category.${c}`)}</Link>
            ))}
          </nav>
          <div className="l-cluster">
            {balance !== null ? (
              <Link className={sp.affordable === "1" ? "c-btn c-btn--sm" : "c-btn c-btn--sm c-btn--secondary"}
                href={link({ affordable: sp.affordable === "1" ? undefined : "1" })}>
                {t("affordable")}
              </Link>
            ) : null}
            <nav className="l-cluster" aria-label={t("sortLabel")} style={{ ["--cluster" as string]: "4px" }}>
              {SORTS.map((s) => (
                <Link key={s} className={(sp.sort ?? "featured") === s ? "c-btn c-btn--sm" : "c-btn c-btn--sm c-btn--quiet"}
                  href={link({ sort: s })}>
                  {t(`sort.${s}`)}
                </Link>
              ))}
            </nav>
          </div>
        </div>
        {!products ? <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState> : products.results.length ? (
          <div className="waterfall" style={{ marginTop: 24 }}>
            {products.results.map((p, i) => <ProductCard key={p.slug} product={p} index={i} />)}
          </div>
        ) : (
          <div className="c-empty" style={{ marginTop: 24 }}><p>{t("empty")}</p></div>
        )}
      </div>

      <section id="earn" className="l-section l-section--frost">
        <div className="l-container with-aside">
          <div>
            <h2 className="t-h2">{t("earnTitle")}</h2>
            {!rules ? <LoadState title={tc("unavailable")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState> : null}
            <ul className="earn-list">
              {(rules?.rules ?? []).filter((r) => r.amount > 0).map((r) => (
                <li key={r.code}>
                  <span>{r.title}{r.daily_cap ? <span className="t-meta"> · {t("dailyCap", { n: r.daily_cap })}</span> : null}</span>
                  <b>+{r.amount}</b>
                </li>
              ))}
            </ul>
          </div>
          <aside className="c-card c-card--pad l-stack">
            <h2 className="t-h3">{t("donate.title")}</h2>
            <p>{t("donate.lead")}</p>
            <Link className="c-btn c-btn--lg" href="/shop/donate">{t("donate.cta")}</Link>
          </aside>
        </div>
      </section>
      <PhotoBand photo="moraine-lake-dawn" locale={locale} title={tb("title")} />
    </>
  );
}
