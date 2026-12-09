import { getTranslations } from "next-intl/server";

import { Photo, photoCredit } from "@/components/ui/Photo";
import { PageHead } from "@/components/ui/PageHead";
import { text } from "@/content/resources";
import type { StaticStory } from "@/content/stories";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";

/** A story kept in the repository: cover, sections with photos, and a closing note on how it was written. */
export async function StaticStoryArticle({ story, locale }: { story: StaticStory; locale: string }) {
  const [t, th] = await Promise.all([getTranslations("stories"), getTranslations("home")]);
  const figure = (id: string, priority = false) => {
    const { caption, credit } = photoCredit(id, locale, th("hero.photoBy"));
    return (
      <figure className="story-article__figure">
        <Photo id={id} sizes="(max-width: 900px) 100vw, 820px" className="story-article__photo" alt={caption} priority={priority} />
        <figcaption className="t-meta">{caption} · {credit}</figcaption>
      </figure>
    );
  };
  return (
    <>
      <PageHead title={text(story.title, locale)} crumbs={<Link href="/stories">{t("title")}</Link>} />
      <article className="l-container story-article">
        <p className="t-meta">{formatDate(`${story.publishedOn}T12:00:00-05:00`, locale)}</p>
        <p className="c-notice story-article__note" role="note">{text(story.note, locale)}</p>
        <p className="t-lead story-article__excerpt">{text(story.excerpt, locale)}</p>
        {figure(story.cover, true)}
        <div className="prose story-article__body">
          {story.sections.map((section) => (
            <section key={section.heading.en}>
              <h2>{text(section.heading, locale)}</h2>
              {section.paragraphs.map((p) => <p key={p.en.slice(0, 40)}>{text(p, locale)}</p>)}
              {section.photo && section.photo !== story.cover ? figure(section.photo) : null}
            </section>
          ))}
        </div>
        <div className="l-cluster story-article__actions">
          <Link className="c-btn" href="/mentorship">{t("findCompanion")}</Link>
          <Link className="c-btn c-btn--secondary" href="/volunteer">{t("becomeVolunteer")}</Link>
        </div>
      </article>
    </>
  );
}
