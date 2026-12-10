import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AgentSymbol } from "@/components/assistant/AgentSymbol";
import { LogoEngraving } from "@/components/brand/Logo";
import { PageHead } from "@/components/ui/PageHead";
import { Link, redirect } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.hub" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/assistant") };
}

const AGENTS = [
  { key: "settlement", href: "/assistant/settlement" },
  { key: "career", href: "/assistant/career" },
  { key: "language", href: "/assistant/language" },
  { key: "wellbeing", href: null },
] as const;

/**
 * The assistants, side by side. Members choose; nothing routes them silently. Old links with
 * a question (/assistant?q=…) still open the settlement chat with that question.
 */
export default async function AssistantHub({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ q?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { q } = await searchParams;
  if (q) redirect({ href: `/assistant/settlement?q=${encodeURIComponent(q.slice(0, 500))}`, locale });
  const t = await getTranslations("assistant.hub");

  return (
    <>
      <PageHead title={t("title")} />
      <section className="lake-field agent-band" data-tone="dark" aria-labelledby="agents-h">
        <LogoEngraving className="lake-field__lines" />
        <div className="l-container">
          <h2 id="agents-h" className="u-visually-hidden">{t("title")}</h2>
          <ul className="agent-grid">
            {AGENTS.map(({ key, href }) => (
              <li key={key} className={`agent-card glass glass--dark${href ? " glass--lift" : ""}`}>
                <div className="agent-card__media"><AgentSymbol kind={key} /></div>
                <h2>
                  {href ? <Link className="agent-card__go" href={href}>{t(`${key}.title`)}</Link> : t(`${key}.title`)}
                </h2>
                <p className="agent-card__status">{t(`${key}.status`)}</p>
                {key === "wellbeing" ? (
                  <ul className="agent-card__crisis">
                    <li>{t("wellbeing.crisis")} <a href="https://988.ca/" target="_blank" rel="noopener noreferrer">988.ca</a></li>
                    <li>{t("wellbeing.emergency")}</li>
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
          <p className="agent-band__more"><Link href="/assistant/how-it-works">{t("howItWorks")}</Link></p>
        </div>
      </section>
    </>
  );
}
