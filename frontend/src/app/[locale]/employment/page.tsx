import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PostRow } from "@/components/forum/PostRow";
import { CareerNetwork } from "@/components/employment/CareerNetwork";
import { EmploymentHero } from "@/components/employment/EmploymentHero";
import { HelpLanes } from "@/components/employment/HelpLanes";
import { PrepCards } from "@/components/employment/PrepCards";
import { ReviewPanelDiagram } from "@/components/employment/ReviewPanelDiagram";
import { JobsModule } from "@/components/jobs/JobsModule";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { Photo, photoCredit } from "@/components/ui/Photo";
import { RetryButton } from "@/components/ui/RetryButton";
import { Icon } from "@/components/ui/Icon";
import { JOB_SOURCES } from "@/content/resources";
import { Link } from "@/i18n/navigation";
import type { JobSummary, Paginated, Post } from "@/lib/types";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

export const revalidate = 0;

// One accent per job board, used by its monogram and the glow behind it
const BOARD_ACCENTS = ["#e8787f", "#7cc4d6", "#ffd27a"];

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "employment" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/employment") };
}

/**
 * Employment: a workplace photograph → seven ways COAN helps → the review panel under the night
 * sky → latest jobs by category, the career network and job boards on the night ground → the
 * community's own opportunities and preparation cards in daylight → the closing Milky Way.
 * Each live block (jobs, forum) fails on its own; the rest of the page always renders.
 */
export default async function EmploymentPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tc, th, feed, jobs] = await Promise.all([
    getTranslations("employment"), getTranslations("common"), getTranslations("home"),
    backend<Paginated<Post>>("/forum/posts?community=careers&sort=new&page_size=5", { auth: false, revalidate: 60 }).catch(() => null),
    backend<JobSummary>("/jobs/summary", { auth: false }).catch(() => null),
  ]);
  const sky = photoCredit("tremblant-night-sky", locale, th("hero.photoBy"));
  const milkyWay = photoCredit("jasper-milky-way", locale, th("hero.photoBy"));
  return (
    <>
      <PageHead title={t("title")}
        actions={<Link className="c-btn c-btn--primary" href="/forum/submit?community=careers">{t("share")}</Link>} />
      <EmploymentHero />
      <div className="daylight">
        <div className="l-container">
          <HelpLanes />
        </div>
      </div>
      {/* Under the night sky: the review panel */}
      <section className="star-band star-band--intro" data-tone="dark" aria-labelledby="employment-panel-h">
        <Photo id="tremblant-night-sky" sizes="100vw" className="star-band__bg" />
        <div className="l-container star-band__inner employment-intro">
          <h2 id="employment-panel-h">{t("panelTitle")}</h2>
          <div className="employment-actions">
            <Link href="/assistant/career"><strong>{t("panelCta")}</strong><Icon name="external" size={20} /></Link>
          </div>
        </div>
        <p className="star-band__credit"><span>{sky.caption}</span><span>{sky.credit}</span></p>
      </section>
      {/* The night carries on below the photograph: the panel, latest jobs, the network, job boards */}
      <div className="night" data-tone="dark">
        <div className="l-container">
          <section className="community-section" aria-labelledby="employment-panel-h">
            <ReviewPanelDiagram headingId="employment-panel-h" />
          </section>
          <JobsModule summary={jobs} retry={<RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />} />
          <CareerNetwork />
          <section className="community-section employment-sources" aria-labelledby="sources-h">
            <div className="section-row"><h2 id="sources-h" className="t-h2">{t("sourcesTitle")}</h2></div>
            <div className="board-grid">
              {JOB_SOURCES.map((source, i) => (
                <a key={source.name} className="night-card board-card" style={{ ["--accent" as string]: BOARD_ACCENTS[i % BOARD_ACCENTS.length] }}
                  href={source.url} target="_blank" rel="noopener noreferrer">
                  <span className="board-card__mark" aria-hidden="true">{(source.name.match(/[A-Z]/g) ?? [source.name[0]]).join("").slice(0, 2)}</span>
                  <span className="board-card__feed" aria-hidden="true">{Array.from({ length: 8 }, (_, k) => <i key={k} />)}</span>
                  <h3>{source.name}</h3>
                  <span className="board-card__go">{t("visit")}<Icon name="external" size={16} /></span>
                </a>
              ))}
            </div>
          </section>
        </div>
      </div>
      {/* A light, lightly textured band for contrast before the closing photograph */}
      <div className="daylight">
        <div className="l-container">
          <section className="community-section" aria-labelledby="community-h">
            <div className="section-row"><h2 id="community-h" className="t-h2">{t("communityTitle")}</h2><Link className="text-link" href="/forum/c/careers">{t("forum")}</Link></div>
            {feed ? feed.results.length ? <ol className="post-list">{feed.results.map((post) => <PostRow key={post.id} post={post} />)}</ol>
              : <LoadState title={t("communityEmpty")}><Link className="c-btn c-btn--primary" href="/forum/submit?community=careers">{t("share")}</Link></LoadState>
              : <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState>}
          </section>
          <section className="community-section" aria-labelledby="prep-h">
            <div className="section-row"><h2 id="prep-h" className="t-h2">{t("guidesTitle")}</h2></div>
            <PrepCards />
          </section>
        </div>
      </div>
      {/* Closing band: the Milky Way over the Rockies, and the next career event */}
      <section className="star-band star-band--cta" data-tone="dark" aria-labelledby="employment-events-h">
        <Photo id="jasper-milky-way" sizes="100vw" className="star-band__bg" />
        <div className="l-container star-band__inner">
          <h2 id="employment-events-h" className="t-h1">{t("eventsTitle")}</h2>
          <Link className="c-btn c-btn--primary" href="/events?category=career">{t("eventsCta")}</Link>
        </div>
        <p className="star-band__credit"><span>{milkyWay.caption}</span><span>{milkyWay.credit}</span></p>
      </section>
    </>
  );
}
