import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Art } from "@/components/ui/Art";
import { GuideArticle } from "@/components/resources/GuideArticle";
import { StaticStoryArticle } from "@/components/resources/StaticStoryArticle";
import { getGuide, text } from "@/content/resources";
import { getStaticStory } from "@/content/stories";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { getStory, mediaUrl } from "@/server/cms";
import { Breadcrumb } from "@/components/ui/Breadcrumb";

export const revalidate = 300;

export async function generateMetadata({ params }: { params: Promise<{ locale: string; slug: string }> }): Promise<Metadata> {
  const { locale, slug } = await params;
  const guide = getGuide(slug);
  if (guide) return { title: text(guide.title, locale), description: text(guide.summary, locale) };
  const written = getStaticStory(slug);
  if (written) return { title: text(written.title, locale), description: text(written.excerpt, locale) };
  const story = await getStory(locale, slug);
  return story ? { title: story.title, description: story.excerpt } : {};
}

/** Body blocks come from Wagtail's editor (staff-authored, sanitised by Wagtail's rich-text whitelist). */
function Block({ block }: { block: { type: string; value: unknown } }) {
  switch (block.type) {
    case "heading":
      return <h2 className="t-h3">{String(block.value)}</h2>;
    case "paragraph":
      // eslint-disable-next-line react/no-danger -- sanitised Wagtail rich text
      return <div dangerouslySetInnerHTML={{ __html: String(block.value) }} />;
    case "quote": {
      const v = block.value as { text: string; attribution?: string };
      return (
        <blockquote style={{ margin: 0, paddingLeft: 20, borderLeft: "3px solid var(--maple-600)" }}>
          <p className="t-lead">{v.text}</p>
          {v.attribution ? <footer className="t-meta">— {v.attribution}</footer> : null}
        </blockquote>
      );
    }
    default:
      return null;
  }
}

export default async function StoryPage({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const guide = getGuide(slug);
  if (guide) return <GuideArticle guide={guide} locale={locale} />;
  const written = getStaticStory(slug);
  if (written) return <StaticStoryArticle story={written} locale={locale} />;
  const [t, story] = await Promise.all([getTranslations("stories"), getStory(locale, slug)]);
  if (!story) notFound();
  return (
    <article className="l-container l-section--tight" style={{ maxWidth: 880 }}>
      <Breadcrumb><Link href="/stories">{t("title")}</Link></Breadcrumb>
      <p className="t-meta">{formatDate(story.published_on, locale)}{story.author_name ? ` · ${story.author_name}` : ""}</p>
      <h1 className="t-h1" style={{ margin: "12px 0 24px" }}>{story.title}</h1>
      <p className="t-lead" style={{ marginBottom: 32 }}>{story.excerpt}</p>
      <Art kind="story" src={mediaUrl(story.cover?.url)} ratio="16 / 9" />
      <div className="prose" style={{ marginTop: 32 }}>
        {story.body.map((b) => <Block key={b.id} block={b} />)}
      </div>
    </article>
  );
}
