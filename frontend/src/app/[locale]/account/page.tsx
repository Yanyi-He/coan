import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AccountNav } from "@/components/account/AccountNav";
import { CheckInButton } from "@/components/account/CheckInButton";
import { ResendVerification } from "@/components/account/ResendVerification";
import { DateBlock } from "@/components/ui/DateBlock";
import { Link } from "@/i18n/navigation";
import { formatDate, formatNumber } from "@/lib/format";
import { ownName } from "@/lib/names";
import type { Dashboard } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "account" });
  return { title: t("title"), robots: { index: false } };
}

export default async function AccountPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ welcome?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, data, { welcome }] = await Promise.all([getTranslations("account"), backend<Dashboard>("/me/dashboard"), searchParams]);
  const { me } = data;
  const points = me.points ?? { balance: 0, lifetime: 0, level: "newcomer", next_level_at: null };
  const progress = points.next_level_at ? Math.min(100, Math.round((points.lifetime / points.next_level_at) * 100)) : 100;

  return (
    <div className="l-container l-section--tight">
      <h1 className="t-h1">{t("greeting", { name: ownName(me, locale) })}</h1>
      <p className="t-lead" style={{ margin: "8px 0 32px" }}>{welcome ? t("welcome") : t("lead")}</p>
      <AccountNav />

      {!me.email_verified ? (
        <div className="c-notice c-notice--warning l-cluster" style={{ justifyContent: "space-between", marginBottom: 24 }}>
          <span>{t("verifyBanner", { email: me.email })}</span>
          <ResendVerification />
        </div>
      ) : null}

      <div className="dash">
        <section className="span-4 c-card c-card--pad on-dark l-stack" style={{ background: "var(--lake-900)", borderColor: "var(--lake-900)", color: "var(--text-on-dark)" }}>
          <p className="t-small">{t("points.balance")}</p>
          <p className="t-display t-num" style={{ fontSize: "3.4rem" }}>{formatNumber(points.balance, locale)}</p>
          <p className="t-small">{t(`levels.${points.level}`)} · {t("points.lifetime", { n: formatNumber(points.lifetime, locale) })}</p>
          <div className="level-meter" aria-hidden="true"><span style={{ width: `${progress}%` }} /></div>
          <p className="t-small" style={{ color: "var(--text-on-dark-muted)" }}>
            {points.next_level_at ? t("points.next", { n: formatNumber(points.next_level_at - points.lifetime, locale) }) : t("points.top")}
          </p>
          <CheckInButton />
        </section>

        <section className="span-8 c-card c-card--pad" aria-labelledby="ledger-h">
          <div className="toolbar">
            <h2 id="ledger-h" className="t-h4">{t("ledger")}</h2>
            <Link className="c-link t-small" href="/shop">{t("spend")}</Link>
          </div>
          {data.ledger.length ? (
            <ul className="ledger">
              {data.ledger.map((e) => (
                <li key={e.id}>
                  <span>{e.title} <span className="t-meta">· {formatDate(e.created_at, locale)}</span></span>
                  <span className={e.delta >= 0 ? "plus" : "minus"}>{e.delta >= 0 ? `+${e.delta}` : e.delta}</span>
                </li>
              ))}
            </ul>
          ) : <p className="t-meta">{t("noLedger")}</p>}
        </section>

        <section className="span-6 c-card c-card--pad" aria-labelledby="regs-h">
          <div className="toolbar">
            <h2 id="regs-h" className="t-h4">{t("upcomingEvents")}</h2>
            <Link className="c-link t-small" href="/account/events">{t("all")}</Link>
          </div>
          {data.registrations.length ? (
            <ul className="event-list">
              {data.registrations.map((r) => (
                <li key={r.id} className="l-cluster" style={{ padding: "12px 0", borderBottom: "1px solid var(--line)", flexWrap: "nowrap" }}>
                  <DateBlock iso={r.event.starts_at} locale={locale} />
                  <div>
                    <Link href={`/events/${r.event.slug}`} style={{ fontWeight: 600 }}>{r.event.title}</Link>
                    <p className="t-meta">{t(`registration.${r.status}`)}</p>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="t-meta">{t("noEvents")} <Link className="c-link" href="/events">{t("browseEvents")}</Link></p>
          )}
        </section>

        <section className="span-6 c-card c-card--pad" aria-labelledby="mentor-h">
          <div className="toolbar">
            <h2 id="mentor-h" className="t-h4">{t("mentorship")}</h2>
            <Link className="c-link t-small" href="/mentorship/matches">{t("all")}</Link>
          </div>
          {data.matches.length ? (
            <ul className="ledger">
              {data.matches.map((m) => (
                <li key={m.id}>
                  <span>{m.partner.user.display_name || m.partner.user.username} <span className="t-meta">· {t(`roles.${m.my_role}`)}</span></span>
                  <span className="c-badge">{t(`matchStatus.${m.status}`)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="t-meta">{t("noMatches")} <Link className="c-link" href="/mentorship">{t("findMentor")}</Link></p>
          )}
        </section>

        <section className="span-12 c-card c-card--pad" aria-labelledby="ref-h">
          <h2 id="ref-h" className="t-h4">{t("referral.title")}</h2>
          <p className="t-meta" style={{ margin: "8px 0 12px" }}>{t("referral.body")}</p>
          <code className="c-tag" style={{ fontSize: "1rem" }}>{me.referral_code}</code>
        </section>
      </div>
    </div>
  );
}
