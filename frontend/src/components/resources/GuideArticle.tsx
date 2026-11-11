import { getTranslations } from "next-intl/server";

import { PageHead } from "@/components/ui/PageHead";
import { GUIDES, RESOURCE_REVIEWED_AT, text, type Guide } from "@/content/resources";
import { Link } from "@/i18n/navigation";

export async function GuideArticle({ guide, locale }: { guide: Guide; locale: string }) {
  const [t, ts] = await Promise.all([getTranslations("resources"), getTranslations("stories")]);
  const related = GUIDES.filter((g) => g.slug !== guide.slug && (g.topic === guide.topic || g.slug === "find-settlement-support")).slice(0, 3);
  return <>
    <PageHead title={text(guide.title, locale)} lead={text(guide.summary, locale)} crumbs={<Link href="/stories">{ts("title")}</Link>} />
    <article className="l-container resource-article">
      <p className="source-note">{t("scope")}: {text(guide.scope, locale)} · {t("reviewed", { date: RESOURCE_REVIEWED_AT })}</p>
      <div className="prose">{guide.sections.map((section) => <section key={section.title.en}><h2>{text(section.title, locale)}</h2><p>{text(section.body, locale)}</p></section>)}
        <section><h2>{t("nextSteps")}</h2><ul>{guide.steps.map((step) => <li key={step.en}>{text(step, locale)}</li>)}</ul></section>
      </div>
      <div className="resource-article__source"><a className="text-link" href={guide.source} target="_blank" rel="noopener noreferrer">{t("source")}</a><p className="source-note" style={{ marginTop: 12 }}>{locale === "zh" ? "COAN 整理的简短入门说明。具体要求、资格与最新安排，请查看原服务机构资料。" : "A short starting-point guide prepared by COAN. Check the original provider for current requirements, eligibility and arrangements."}</p></div>
      <div className="l-cluster" style={{ marginTop: 28 }}><Link className="c-btn" href={guide.topic === "employment" ? "/forum/c/careers" : "/forum"}>{t("askCommunity")}</Link><Link className="c-btn c-btn--secondary" href="/mentorship">{locale === "zh" ? "找一位过来人" : "Find someone who has been there"}</Link></div>
      <section className="community-section"><h2 className="t-h2" style={{ marginBottom: 24 }}>{t("related")}</h2><div className="resource-list">{related.map((g) => <Link key={g.slug} className="resource-list__item" href={`/stories/${g.slug}`}><div><h3>{text(g.title, locale)}</h3><p>{text(g.summary, locale)}</p></div></Link>)}</div></section>
    </article>
  </>;
}
