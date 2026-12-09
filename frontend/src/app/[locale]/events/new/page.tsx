import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { EventForm } from "@/components/events/EventForm";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { getSession } from "@/server/session";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "events.form" });
  return { title: t("pageTitle"), robots: { index: false } };
}

export default async function NewEventPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, te, session] = await Promise.all([getTranslations("events.form"), getTranslations("events"), getSession()]);
  return (
    <>
      <PageHead title={t("pageTitle")} lead={t("lead")} crumbs={<Link href="/events">{te("title")}</Link>} />
      <div className="l-container l-section--tight with-aside">
        <EventForm contactName={session?.user.display_name || session?.user.username || ""} />
        <aside className="aside-sticky">
          <div className="c-card c-card--pad">
            <h2 className="t-h4">{t("howTitle")}</h2>
            <ol className="prose t-small" style={{ marginTop: 8, paddingLeft: "1.2em" }}>
              {(t.raw("howSteps") as string[]).map((s) => <li key={s}>{s}</li>)}
            </ol>
          </div>
        </aside>
      </div>
    </>
  );
}
