import type { Metadata } from "next";
import Image from "next/image";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { EventRow } from "@/components/events/EventRow";
import { PlantingFeature } from "@/components/events/PlantingFeature";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { RetryButton } from "@/components/ui/RetryButton";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { Link } from "@/i18n/navigation";
import type { EventSummary, Paginated } from "@/lib/types";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

const TABS = [
  { key: "upcoming", query: "when=upcoming" },
  { key: "official", query: "when=upcoming&origin=official" },
  { key: "community", query: "when=upcoming&origin=community" },
  { key: "past", query: "when=past" },
] as const;
const CATEGORIES = ["workshop", "info_session", "career", "networking", "social", "family", "wellness", "volunteering"];
type Search = { tab?: string; category?: string; online?: string; page?: string };

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "events" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/events") };
}

function EventLoading({ label }: { label: string }) {
  return <div className="loading-list" role="status" aria-busy="true"><span className="u-visually-hidden">{label}</span><div className="c-skeleton" /><div className="c-skeleton" /><div className="c-skeleton" /></div>;
}

async function EventResults({ query, filtered, previousHref, nextHref }: {
  query: string; filtered: boolean; previousHref: string; nextHref: string;
}) {
  const [t, tc, data] = await Promise.all([
    getTranslations("events"), getTranslations("common"),
    backend<Paginated<EventSummary>>(`/events?${query}`).catch(() => null),
  ]);
  if (!data) return <LoadState title={t("loadError")} body={tc("unavailableBody")} error>
    <RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />
  </LoadState>;
  if (!data.results.length) return <LoadState title={t("empty.title")} body={t("empty.body")}>
    {filtered ? <Link className="c-btn c-btn--secondary" href="/events#calendar">{tc("clearFilters")}</Link> : null}
    <Link className="c-btn" href="/events/new">{t("propose")}</Link>
  </LoadState>;
  return <>
    <ol className="event-list event-list--editorial">{data.results.map((event) => <EventRow key={event.slug} event={event} />)}</ol>
    {data.next || data.previous ? <nav className="c-pagination" aria-label={t("pagination")}>
      {data.previous ? <Link className="c-btn c-btn--secondary" href={previousHref} rel="prev">{t("prev")}</Link> : <span />}
      {data.next ? <Link className="c-btn c-btn--secondary" href={nextHref} rel="next">{t("next")}</Link> : null}
    </nav> : null}
  </>;
}

export default async function EventsPage({ params, searchParams }: {
  params: Promise<{ locale: string }>; searchParams: Promise<Search>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [sp, t, te, tc, tb] = await Promise.all([searchParams, getTranslations("events"), getTranslations("events.editorial"), getTranslations("common"), getTranslations("bands.events")]);
  const tab = TABS.find((x) => x.key === sp.tab) ?? TABS[0];
  const category = sp.category && CATEGORIES.includes(sp.category) ? sp.category : undefined;
  const page = Math.max(1, Math.trunc(Number(sp.page)) || 1);
  const query = new URLSearchParams(tab.query);
  if (category) query.set("category", category);
  if (sp.online === "1") query.set("online", "1");
  query.set("page", String(page));
  const link = (patch: Record<string, string | undefined>) => {
    const next = new URLSearchParams();
    for (const [key, value] of Object.entries({ tab: tab.key, category, online: sp.online === "1" ? "1" : undefined, ...patch })) {
      if (value) next.set(key, value);
    }
    return `/events?${next}#calendar`;
  };
  return <>
    <PageHead title={t("title")} actions={<Link className="c-btn c-btn--primary" href="/events/new">{t("propose")}</Link>} />
    <div className="l-container">
      <section className="community-section">
        <div className="section-row"><div><h2 className="t-h2">{te("featureTitle")}</h2></div></div>
        <PlantingFeature />
      </section>
      <section className="community-section" id="calendar">
        <div className="section-row"><div><h2 className="t-h2">{te("liveTitle")}</h2></div></div>
        <div className="event-controls">
          <div className="toolbar">
            <nav className="c-tabs" aria-label={t("tabsLabel")}>{TABS.map((x) => <Link key={x.key} href={link({ tab: x.key, page: undefined })} aria-current={x.key === tab.key ? "page" : undefined}>{t(`tabs.${x.key}`)}</Link>)}</nav>
            <Link className="c-btn c-btn--secondary c-btn--sm" href={link({ online: sp.online === "1" ? undefined : "1", page: undefined })} aria-current={sp.online === "1" ? "true" : undefined}>{sp.online === "1" ? t("showAll") : t("onlineOnly")}</Link>
          </div>
          <nav className="event-filters" aria-label={t("categories")}>
            <Link href={link({ category: undefined, page: undefined })} aria-current={!category ? "page" : undefined}>{t("allCategories")}</Link>
            {CATEGORIES.map((c) => <Link key={c} href={link({ category: c, page: undefined })} aria-current={category === c ? "page" : undefined}>{t(`category.${c}`)}</Link>)}
          </nav>
        </div>
        {tab.key === "community" ? <p className="c-notice" style={{ marginBottom: 20 }}>{t("communityNotice")}</p> : null}
        <Suspense key={query.toString()} fallback={<EventLoading label={tc("loading")} />}>
          <EventResults query={query.toString()} filtered={Boolean(category || sp.online === "1" || tab.key !== "upcoming")}
            previousHref={link({ page: String(Math.max(1, page - 1)) })} nextHref={link({ page: String(page + 1) })} />
        </Suspense>
      </section>
      <section className="community-section event-archive" data-scroll-story>
        <figure style={{ margin: 0 }}><div className="event-archive__photo"><Image src="/images/community/planting-2025.jpg" alt={te("photo2025")} fill sizes="(max-width: 680px) 100vw, 50vw" /></div><figcaption className="source-note" style={{ marginTop: 9 }}>{te("photo2025")}</figcaption></figure>
        <div className="event-archive__copy"><h2>{te("archiveTitle")}</h2><p>{te("archiveBody")}</p><Link className="c-btn c-btn--action" href="/volunteer">{te("joinNext")}</Link></div>
      </section>
    </div>
    <PhotoBand photo="toronto-night-dvp" locale={locale} title={tb("title")} cta={{ href: "/events/new", label: tb("cta") }} />
  </>;
}
