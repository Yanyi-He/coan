import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PostRow } from "@/components/forum/PostRow";
import { GuideList } from "@/components/resources/GuideList";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { RetryButton } from "@/components/ui/RetryButton";
import { Icon } from "@/components/ui/Icon";
import { GUIDES, JOB_SOURCES, text } from "@/content/resources";
import { Link } from "@/i18n/navigation";
import type { Paginated, Post } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("employment");
  return { title: t("title"), description: t("lead") };
}

export default async function EmploymentPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tc, feed] = await Promise.all([
    getTranslations("employment"), getTranslations("common"),
    backend<Paginated<Post>>("/forum/posts?community=careers&sort=new&page_size=5", { auth: false, revalidate: 60 }).catch(() => null),
  ]);
  const actions = [
    { key: "resume", href: "/mentorship/people?role=mentor&topic=resume" },
    { key: "network", href: "/events?category=networking" },
    { key: "discuss", href: "/forum/c/careers" },
  ] as const;
  return (
    <>
      <PageHead title={t("title")} lead={t("lead")}
        actions={<Link className="c-btn c-btn--primary" href="/forum/submit?community=careers">{t("share")}</Link>} />
      <div className="l-container">
        <section className="community-section employment-intro">
          <div><h2>{t("introTitle")}</h2><p className="t-lead" style={{ marginTop: 22, fontSize: 17 }}>{t("introBody")}</p></div>
          <div className="employment-actions">{actions.map((a) => <Link key={a.key} href={a.href}><div><strong>{t(`${a.key}Title`)}</strong><p>{t(`${a.key}Body`)}</p></div><Icon name="external" size={20} /></Link>)}</div>
        </section>
        <section className="community-section" data-scroll-story>
          <div className="section-row"><div><h2 className="t-h2">{t("sourcesTitle")}</h2><p>{t("sourcesLead")}</p></div></div>
          <div className="opportunity-list">{JOB_SOURCES.map((source) => <article className="opportunity" key={source.name}>
            <div><h3>{source.name}</h3><p>{text(source.body, locale)}</p><p className="source-note">{text(source.scope, locale)}</p></div>
            <a className="c-btn c-btn--secondary" href={source.url} target="_blank" rel="noopener noreferrer">{t("visit")}</a>
          </article>)}</div>
          <p className="source-note" style={{ marginTop: 24 }}>{t("sourcesNote")} <a href="https://settlement.org/ontario/employment/find-a-job/job-listings/where-can-i-find-general-job-listing-websites/" target="_blank" rel="noopener noreferrer">Settlement.Org</a></p>
        </section>
        <section className="community-section" data-scroll-story>
          <div className="section-row"><div><h2 className="t-h2">{t("communityTitle")}</h2><p>{t("communityLead")}</p></div><Link className="text-link" href="/forum/c/careers">{t("forum")}</Link></div>
          {feed ? feed.results.length ? <ol className="post-list">{feed.results.map((post) => <PostRow key={post.id} post={post} />)}</ol>
            : <LoadState title={t("communityEmpty")}><Link className="c-btn" href="/forum/submit?community=careers">{t("share")}</Link></LoadState>
            : <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState>}
        </section>
        <section className="community-section" data-scroll-story>
          <div className="section-row"><h2 className="t-h2">{t("guidesTitle")}</h2></div>
          <GuideList locale={locale} guides={GUIDES.filter((guide) => guide.topic === "employment")} />
        </section>
      </div>
      <section className="employment-band" data-tone="dark" data-scroll-story><div className="l-container section-row"><div><h2 className="t-h2">{t("eventsTitle")}</h2><p>{t("eventsBody")}</p></div><Link className="text-link" href="/events?category=career">{t("eventsCta")}</Link></div></section>
    </>
  );
}
