import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { EventRow } from "@/components/events/EventRow";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { EventSummary, Paginated } from "@/lib/types";
import { backend } from "@/server/backend";

const TABS = [
  { key: "upcoming", query: "when=upcoming" },
  { key: "official", query: "when=upcoming&origin=official" },
  { key: "community", query: "when=upcoming&origin=community" },
  { key: "past", query: "when=past" },
] as const;
const CATEGORIES = ["workshop", "info_session", "career", "networking", "social", "family", "wellness", "volunteering"];

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("events");
  return { title: t("title"), description: t("lead") };
}

export default async function EventsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ tab?: string; category?: string; online?: string; page?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("events");
  const tab = TABS.find((x) => x.key === sp.tab) ?? TABS[0];
  const query = new URLSearchParams(tab.query);
  if (sp.category && CATEGORIES.includes(sp.category)) query.set("category", sp.category);
  if (sp.online === "1") query.set("online", "1");
  query.set("page", String(Math.max(1, Number(sp.page) || 1)));
  const data = await backend<Paginated<EventSummary>>(`/events?${query}`).catch(() => null);

  const link = (patch: Record<string, string | undefined>) => {
    const next = new URLSearchParams();
    for (const [k, v] of Object.entries({ tab: tab.key, category: sp.category, online: sp.online, ...patch })) if (v) next.set(k, v);
    return `/events?${next}`;
  };

  return (
    <>
      <PageHead
        title={t("title")}
        lead={t("lead")}
        actions={<Link className="c-btn c-btn--primary c-btn--lg" href="/events/new">{t("propose")}</Link>}
      />
      <div className="l-container l-section--tight with-aside">
        <div>
          <nav className="c-tabs" aria-label={t("tabsLabel")} style={{ marginBottom: 8 }}>
            {TABS.map((x) => (
              <Link key={x.key} href={link({ tab: x.key, page: undefined })} aria-current={x.key === tab.key ? "page" : undefined}>
                {t(`tabs.${x.key}`)}
              </Link>
            ))}
          </nav>
          {tab.key === "community" ? <p className="c-notice" style={{ margin: "16px 0" }}>{t("communityNotice")}</p> : null}
          {!data ? (
            <p className="c-notice c-notice--error">{t("loadError")}</p>
          ) : data.results.length === 0 ? (
            <div className="c-empty" style={{ marginTop: 16 }}>
              <h2 className="t-h4">{t("empty.title")}</h2>
              <p className="t-meta">{t("empty.body")}</p>
              <Link className="c-btn" href="/events/new">{t("propose")}</Link>
            </div>
          ) : (
            <ol className="event-list">
              {data.results.map((e) => <EventRow key={e.slug} event={e} />)}
            </ol>
          )}
          {data && (data.next || data.previous) ? (
            <nav className="c-pagination" aria-label={t("pagination")}>
              {data.previous ? <Link className="c-btn c-btn--secondary" href={link({ page: String((Number(sp.page) || 1) - 1) })}>{t("prev")}</Link> : <span />}
              {data.next ? <Link className="c-btn c-btn--secondary" href={link({ page: String((Number(sp.page) || 1) + 1) })}>{t("next")}</Link> : null}
            </nav>
          ) : null}
        </div>
        <aside className="aside-sticky">
          <nav aria-labelledby="cat-h">
            <h2 id="cat-h" className="t-h4" style={{ marginBottom: 8 }}>{t("categories")}</h2>
            <ul className="side-list">
              <li><Link href={link({ category: undefined, page: undefined })} aria-current={!sp.category ? "page" : undefined}>{t("allCategories")}</Link></li>
              {CATEGORIES.map((c) => (
                <li key={c}>
                  <Link href={link({ category: c, page: undefined })} aria-current={sp.category === c ? "page" : undefined}>{t(`category.${c}`)}</Link>
                </li>
              ))}
            </ul>
          </nav>
          <Link className="c-btn c-btn--secondary c-btn--block" href={link({ online: sp.online === "1" ? undefined : "1", page: undefined })}>
            {sp.online === "1" ? t("showAll") : t("onlineOnly")}
          </Link>
          <div className="c-card c-card--pad">
            <h2 className="t-h4">{t("host.title")}</h2>
            <p className="t-meta" style={{ marginTop: 8 }}>{t("host.body")}</p>
          </div>
        </aside>
      </div>
    </>
  );
}
