import { getLocale, getTranslations } from "next-intl/server";
import Image from "next/image";
import { LogoMark } from "@/components/brand/Logo";

import { DateBlock } from "@/components/ui/DateBlock";
import { Link } from "@/i18n/navigation";
import { formatPrice, formatTime } from "@/lib/format";
import type { EventSummary } from "@/lib/types";
import { Venue } from "@/components/events/Venue";

export async function EventRow({ event }: { event: EventSummary }) {
  const t = await getTranslations("events");
  const locale = await getLocale();
  const full = event.spots_left === 0;
  const fill = Math.min(100, Math.round((event.registered_count / Math.max(event.capacity, 1)) * 100));

  return (
    <li className="event-row">
      <Link className={`event-row__photo${!event.cover ? " event-row__photo--plain" : ""}`} href={`/events/${event.slug}`} aria-label={event.title}>
        {event.cover ? <Image src={event.cover} alt="" fill sizes="(max-width: 680px) 100vw, 175px" /> : <LogoMark />}
      </Link>
      <DateBlock iso={event.starts_at} locale={locale} />
      <div>
        <div className="l-cluster" style={{ ["--cluster" as string]: "8px", marginBottom: 8 }}>
          <span className={event.origin === "official" ? "c-badge c-badge--official" : "c-badge c-badge--community"}>
            {t(`origin.${event.origin}`)}
          </span>
          <span className="c-badge c-badge--outline">{t(`category.${event.category}`)}</span>
          {event.status !== "published" ? <span className="c-badge c-badge--warn">{t(`status.${event.status}`)}</span> : null}
        </div>
        <h2 className="event-row__title">
          <Link href={`/events/${event.slug}`}>{event.title}</Link>
        </h2>
        <p className="event-row__summary">{event.summary}</p>
        <div className="event-row__facts">
          <span>{formatTime(event.starts_at, locale)} – {formatTime(event.ends_at, locale)}</span>
          <span>{event.is_online ? t("online") : <Venue name={event.venue_name} place={event.city} />}</span>
          <span>{t(`language.${event.language}`)}</span>
          <span>{event.price_cents ? formatPrice(event.price_cents, event.currency, locale) : t("free")}</span>
        </div>
      </div>
      <div className="event-row__side">
        {event.my_status ? (
          <span className="c-badge c-badge--community">{t(`myStatus.${event.my_status}`)}</span>
        ) : (
          <span className="t-meta">{full ? (event.waitlist_enabled ? t("waitlistOpen") : t("full")) : t("spotsLeft", { n: event.spots_left })}</span>
        )}
        <span className="capacity" aria-hidden="true"><span style={{ width: `${fill}%` }} /></span>
        <Link className="c-btn c-btn--secondary c-btn--sm" href={`/events/${event.slug}`}>{t("details")}</Link>
      </div>
    </li>
  );
}
