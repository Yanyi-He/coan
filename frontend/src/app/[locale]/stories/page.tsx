import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PlantingFeature } from "@/components/events/PlantingFeature";
import { GuideList } from "@/components/resources/GuideList";
import { Art } from "@/components/ui/Art";
import { PageHead } from "@/components/ui/PageHead";
import { Photo } from "@/components/ui/Photo";
import { RetryButton } from "@/components/ui/RetryButton";
import { PhotoBand } from "@/components/ui/PhotoBand";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { text } from "@/content/resources";
import { STATIC_STORIES } from "@/content/stories";
import { listStoriesState, mediaUrl } from "@/server/cms";
import { alternates } from "@/lib/alternates";

export const revalidate = 300;
export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "stories" });
  return { title: t("title"), description: t("lead"), alternates: alternates(locale, "/stories") };
}
export default async function StoriesPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tr, tc, tb, data] = await Promise.all([getTranslations("stories"), getTranslations("resources"), getTranslations("common"), getTranslations("bands.stories"), listStoriesState(locale)]);
  return <>
    <PageHead title={t("title")} />
    <div className="l-container">
      <section className="community-section"><div className="section-row"><div><h2 className="t-h2">{tr("guidesTitle")}</h2></div></div><GuideList locale={locale} /></section>
      <section className="community-section" data-scroll-story><div className="section-row"><h2 className="t-h2">{tr("storiesTitle")}</h2></div><PlantingFeature />
        {data.unavailable && STATIC_STORIES.length === 0 ? <div className="load-state" style={{ marginTop: 24 }}><p>{tr("cmsError")}</p><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></div> : null}
        <div className="stories" style={{ marginTop: 28 }}>
          {STATIC_STORIES.map((story) => (
            <Link key={story.slug} href={`/stories/${story.slug}`} className="story">
              <Photo id={story.cover} sizes="(max-width: 700px) 100vw, 33vw" className="story__photo" />
              <span className="t-meta">{formatDate(`${story.publishedOn}T12:00:00-05:00`, locale)}</span>
              <span className="story__title">{text(story.title, locale)}</span>
              <span className="t-meta">{text(story.excerpt, locale)}</span>
            </Link>
          ))}
          {data.items.map((story) => <Link key={story.id} href={`/stories/${story.meta.slug}`} className="story"><Art kind="story" src={mediaUrl(story.cover_thumb?.url)} ratio="16 / 9" /><span className="t-meta">{formatDate(story.published_on, locale)}</span><span className="story__title">{story.title}</span><span className="t-meta">{story.excerpt}</span></Link>)}
        </div>
      </section>
    </div>
    <PhotoBand photo="yukon-aurora" locale={locale} title={tb("title")} cta={{ href: "/volunteer", label: tb("cta") }} />
  </>;
}
