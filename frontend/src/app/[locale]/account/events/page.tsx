import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import { DateBlock } from "@/components/ui/DateBlock";
import { Link } from "@/i18n/navigation";
import { formatTime } from "@/lib/format";
import type { Paginated, Registration } from "@/lib/types";
import { backend } from "@/server/backend";
import { Venue } from "@/components/events/Venue";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "account.events" });
  return { title: t("title"), robots: { index: false } };
}

export default async function MyEventsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ta, data] = await Promise.all([
    getTranslations("account.events"),
    getTranslations("account"),
    backend<Paginated<Registration>>("/events/registrations?upcoming=1&page_size=50"),
  ]);
  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1" style={{ marginBottom: 32 }}>{t("title")}</h1>
      <AccountNav />
      {data.results.length === 0 ? (
        <div className="c-empty"><p>{ta("noEvents")}</p><Link className="c-btn" href="/events">{ta("browseEvents")}</Link></div>
      ) : (
        <ol className="event-list">
          {data.results.map((r) => (
            <li key={r.id} className="event-row">
              <DateBlock iso={r.event.starts_at} locale={locale} />
              <div>
                <h2 className="event-row__title"><Link href={`/events/${r.event.slug}`}>{r.event.title}</Link></h2>
                <p className="event-row__facts">
                  <span>{formatTime(r.event.starts_at, locale)}</span>
                  <span>{r.event.is_online ? t("online") : <Venue name={r.event.venue_name} place={r.event.city} />}</span>
                  <span className="c-badge">{ta(`registration.${r.status}`)}</span>
                  {r.waitlist_position ? <span>{t("position", { n: r.waitlist_position })}</span> : null}
                </p>
              </div>
              {r.checkin_token ? (
                <div className="qr">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={`/api/bff/events/registrations/${r.id}/qr.svg`} alt={t("qrAlt")} width={200} height={200} />
                  <span className="t-meta">{r.checked_in_at ? t("checkedIn") : t("showAtDoor")}</span>
                  <code className="t-small">{r.checkin_token}</code>
                </div>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
