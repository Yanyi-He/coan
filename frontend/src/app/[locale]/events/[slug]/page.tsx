import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ManagePanel } from "@/components/events/ManagePanel";
import { RegisterPanel } from "@/components/events/RegisterPanel";
import { PlantingStory } from "@/components/events/PlantingStory";
import { TREE_EVENT, TREE_EVENT_SLUG } from "@/content/community-events";
import { text } from "@/content/resources";
import { Art } from "@/components/ui/Art";
import { Link } from "@/i18n/navigation";
import { formatDate, formatPrice, formatTime } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import type { EventDetail } from "@/lib/types";
import { backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";
import { Breadcrumb } from "@/components/ui/Breadcrumb";
import { Venue } from "@/components/events/Venue";

const load = (slug: string) => backendOrNull<EventDetail>(`/events/${encodeURIComponent(slug)}`);

export async function generateMetadata({ params }: { params: Promise<{ locale: string; slug: string }> }): Promise<Metadata> {
  const { locale, slug } = await params;
  if (slug === TREE_EVENT_SLUG) return { title: text(TREE_EVENT.title, locale), description: text(TREE_EVENT.summary, locale) };
  const event = await load(slug);
  return event ? { title: event.title, description: event.summary } : {};
}

export default async function EventPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; slug: string }>;
  searchParams: Promise<{ created?: string }>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  if (slug === TREE_EVENT_SLUG) return <PlantingStory locale={locale} />;
  const [t, event, session, { created }] = await Promise.all([
    getTranslations("events"),
    load(slug),
    getSession(),
    searchParams,
  ]);
  if (!event) notFound();
  const where = event.is_online ? t("online") : event.venue_name || event.address ? <Venue name={[event.venue_name, event.address].filter(Boolean).join(", ")} /> : null;

  return (
    <>
      <header className="page-head">
        <div className="l-container">
          <Breadcrumb><Link href="/events">{t("title")}</Link></Breadcrumb>
          <div className="l-cluster" style={{ marginBottom: 12 }}>
            <span className={event.origin === "official" ? "c-badge c-badge--official" : "c-badge c-badge--community"}>
              {t(`origin.${event.origin}`)}
            </span>
            <span className="c-badge c-badge--outline">{t(`category.${event.category}`)}</span>
            {event.status !== "published" ? <span className="c-badge c-badge--warn">{t(`status.${event.status}`)}</span> : null}
          </div>
          <h1 className="t-h1" style={{ maxWidth: "24ch" }}>{event.title}</h1>
          <p className="t-lead">{event.summary}</p>
        </div>
      </header>
      <div className="l-container l-section--tight with-aside">
        <div className="l-stack" style={{ ["--stack" as string]: "28px" }}>
          {created ? <p className="c-notice c-notice--success">{t("createdNotice")}</p> : null}
          {event.origin === "community" ? <p className="c-notice">{t("communityNotice")}</p> : null}
          <Art kind="event" src={event.cover} ratio="21 / 9" />
          <div className="prose">
            <Markdown text={event.body || event.summary} />
          </div>
          {event.machine_translated ? <p className="machine-note">{t("machineTranslated")}</p> : null}
          {event.online_url ? (
            <p className="c-notice c-notice--success">
              {t("onlineLink")} <a className="c-link" href={event.online_url} target="_blank" rel="noopener noreferrer">{event.online_url}</a>
            </p>
          ) : null}
        </div>
        <aside className="aside-sticky">
          <div className="c-card c-card--pad l-stack" style={{ ["--stack" as string]: "20px" }}>
            <dl className="facts">
              <div>
                <dt>{t("when")}</dt>
                <dd>
                  {formatDate(event.starts_at, locale, { weekday: "long" })}
                  <br />
                  {formatTime(event.starts_at, locale)} – {formatTime(event.ends_at, locale)}
                </dd>
              </div>
              <div><dt>{t("where")}</dt><dd>{where || "—"}</dd></div>
              <div><dt>{t("fee")}</dt><dd>{event.price_cents ? `${formatPrice(event.price_cents, event.currency, locale)} · ${t("payAtDoor")}` : t("free")}</dd></div>
              <div><dt>{t("capacity")}</dt><dd>{t("capacityValue", { taken: event.registered_count, total: event.capacity })}</dd></div>
              <div><dt>{t("contact")}</dt><dd>{[event.contact.name, event.contact.email, event.contact.phone].filter(Boolean).join(" · ")}</dd></div>
              <div><dt>{t("languageLabel")}</dt><dd>{t(`language.${event.language}`)}</dd></div>
            </dl>
            <RegisterPanel event={event} signedIn={Boolean(session)} />
          </div>
          {event.can_manage ? (
            <ManagePanel slug={event.slug} canApprove={Boolean(session?.user.is_staff) && event.origin === "community"} />
          ) : null}
        </aside>
      </div>
    </>
  );
}
