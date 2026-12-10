import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AgentSymbol } from "@/components/assistant/AgentSymbol";
import { CoachExample } from "@/components/language/CoachExample";
import { FlowSteps } from "@/components/ui/FlowSteps";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.language" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/assistant/language") };
}

const PRACTICE = [
  { key: "weekly", href: "/language/weekly", symbol: "settlement" },
  { key: "daily", href: "/language#expressions", symbol: "wellbeing" },
  { key: "speaking", href: "/language#speaking", symbol: "career" },
] as const;

/** Language coach, before it opens: the practice loop with a worked example, and what can be practised today. */
export default async function LanguageCoachPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ta, tl] = await Promise.all([
    getTranslations("assistant.language"),
    getTranslations("assistant"),
    getTranslations("language"),
  ]);
  const flow = t.raw("flow") as string[];
  const practiceTitle = { weekly: tl("entries.weekly.title"), daily: tl("entries.daily.title"), speaking: tl("speaking.title") };
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/assistant">{ta("back")}</Link>} />
      <div className="night" data-tone="dark">
        <div className="l-container showcase coach-showcase">
          <div>
            <FlowSteps steps={flow} label={t("title")} />
            <div className="showcase__cta">
              <span className="showcase__status">{t("status")}</span>
            </div>
          </div>
          <CoachExample steps={flow} title={t("exampleTitle")} />
        </div>
      </div>
      <div className="daylight">
        <div className="l-container">
          <section className="community-section" aria-labelledby="practice-h">
            <div className="section-row"><h2 id="practice-h" className="t-h2">{t("practiceTitle")}</h2></div>
            <ul className="help-grid help-grid--3">
              {PRACTICE.map((p) => (
                <li key={p.key} style={{ display: "flex" }}>
                  <Link className="day-card help-card lang-entry" href={p.href} style={{ flex: 1 }}>
                    <span className="lang-entry__mark"><AgentSymbol kind={p.symbol} /></span>
                    <h3>{practiceTitle[p.key]}</h3>
                    <span className="help-card__go">
                      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
                        <path d="M5 12h14M13 6l6 6-6 6" />
                      </svg>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <p style={{ marginTop: 24 }}><Link className="text-link" href="/language">{t("toLanguage")}</Link></p>
          </section>
        </div>
      </div>
    </>
  );
}
