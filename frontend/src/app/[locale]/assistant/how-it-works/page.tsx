import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { AgentInsights } from "@/lib/types";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assistant.how" });
  return { title: t("title"), alternates: alternates(locale, "/assistant/how-it-works") };
}

/** Public, anonymous explanation of the assistant's learning loop with live aggregate numbers. */
export default async function HowItWorksPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, ta] = await Promise.all([getTranslations("assistant.how"), getTranslations("assistant.trace")]);
  const insights = await backend<AgentInsights>("/agent/insights", { auth: false, revalidate: 300 }).catch(() => null);
  const steps = t.raw("steps") as { title: string; body: string }[];

  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/assistant/settlement">{ta("back")}</Link>} />
      <section className="l-section">
        <div className="l-container">
          <ol className="steps">
            {steps.map((s) => (
              <li key={s.title}>
                <h3>{s.title}</h3>
                <p>{s.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
      <section className="l-section l-section--frost">
        <div className="l-container with-aside">
          <div>
            <h2 className="t-h2">{t("liveTitle")}</h2>
            <p className="t-lead">{t("liveLead")}</p>
            {insights ? (
              <table className="arm-table" style={{ marginTop: 32 }}>
                <caption className="u-visually-hidden">{t("liveTitle")}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t("table.strategy")}</th>
                    <th scope="col">{t("table.turns")}</th>
                    <th scope="col">{t("table.reward")}</th>
                    <th scope="col">{t("table.up")}</th>
                    <th scope="col">{t("table.down")}</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(insights.arms).map(([arm, s]) => (
                    <tr key={arm}>
                      <th scope="row">{ta(`arms.${arm}`)}</th>
                      <td>{s.turns}</td>
                      <td>{s.avg_reward.toFixed(2)}</td>
                      <td>{s.thumbs_up}</td>
                      <td>{s.thumbs_down}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="c-notice" style={{ marginTop: 24 }}>{t("unavailable")}</p>
            )}
          </div>
          <aside className="c-card c-card--pad l-stack">
            <h2 className="t-h4">{t("policyTitle")}</h2>
            {insights ? (
              <dl className="facts">
                <div><dt>{t("policy")}</dt><dd>{insights.policy.name}</dd></div>
                <div><dt>{t("version")}</dt><dd>v{insights.policy.version}</dd></div>
                <div><dt>{t("updates")}</dt><dd>{insights.policy.updates}</dd></div>
                {insights.ope ? (
                  <div>
                    <dt>{t("ope")}</dt>
                    <dd>{insights.ope.greedy_dr.toFixed(3)} ({insights.ope.ci95[0].toFixed(2)}–{insights.ope.ci95[1].toFixed(2)}) · {t("vsLogged", { v: insights.ope.logged_mean.toFixed(3) })}</dd>
                  </div>
                ) : null}
              </dl>
            ) : null}
            <p className="t-meta">{t("privacy")}</p>
          </aside>
        </div>
      </section>
    </>
  );
}
