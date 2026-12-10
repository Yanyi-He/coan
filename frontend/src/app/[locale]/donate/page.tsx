import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ArrowDot } from "@/components/ui/Cta";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "donate" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/donate") };
}

/** Symbolic line drawings, one per way of giving (no illustrations of people). */
function Symbol({ kind }: { kind: "items" | "time" | "money" }) {
  return (
    <svg className="give-card__symbol" viewBox="0 0 120 80" aria-hidden="true">
      {kind === "items" ? (
        <g fill="none" stroke="currentColor" strokeWidth="1.4">
          <path d="M38 34h44v32H38z" />
          <path d="M34 26h52v8H34z" />
          <path d="M60 26v40" />
          <circle cx="60" cy="16" r="3" fill="currentColor" stroke="none" />
        </g>
      ) : kind === "time" ? (
        <g fill="none" stroke="currentColor" strokeWidth="1.4">
          <circle cx="60" cy="42" r="26" />
          <circle cx="60" cy="42" r="3" fill="currentColor" stroke="none" />
          <path d="M60 42V24M60 42l12 8" />
        </g>
      ) : (
        <g fill="none" stroke="currentColor" strokeWidth="1.4">
          <circle cx="52" cy="42" r="22" strokeDasharray="3 5" />
          <circle cx="70" cy="42" r="22" strokeDasharray="3 5" />
          <circle cx="61" cy="42" r="3" fill="currentColor" stroke="none" />
        </g>
      )}
    </svg>
  );
}

const WAYS = [
  { key: "items", href: "/shop/donate" },
  { key: "time", href: "/volunteer" },
  { key: "money", href: null },
] as const;

/**
 * Ways to support COAN. Item donations and volunteering link to their existing flows; money
 * donations are shown as "in preparation" with no link and no collection form until COAN can
 * accept payments. No amounts, counts or outcomes are stated.
 */
export default async function DonatePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("donate");

  return (
    <>
      <PageHead title={t("title")} />
      <section className="daylight give-band" aria-labelledby="give-h">
        <div className="l-container">
          <h2 id="give-h" className="u-visually-hidden">{t("waysTitle")}</h2>
          <ul className="give-grid">
            {WAYS.map(({ key, href }) => (
              <li key={key} className={`give-card glass glass--light${href ? " glass--lift" : " give-card--pending"}`}>
                <div className="give-card__media">
                  <Symbol kind={key} />
                </div>
                <h3>{t(`${key}.title`)}</h3>
                {href ? (
                  <Link className="give-card__go" href={href}>
                    <span>{t(`${key}.status`)}</span>
                    <ArrowDot />
                  </Link>
                ) : (
                  <p className="give-card__status">{t(`${key}.status`)}</p>
                )}
              </li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
