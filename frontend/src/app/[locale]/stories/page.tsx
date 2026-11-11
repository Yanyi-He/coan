import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Art } from "@/components/ui/Art";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { listStories, mediaUrl } from "@/server/cms";

export const revalidate = 300;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("stories");
  return { title: t("title"), description: t("lead") };
}

export default async function StoriesPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, stories] = await Promise.all([getTranslations("stories"), listStories(locale)]);
  return (
    <>
      <PageHead title={t("title")} lead={t("lead")} />
      <div className="l-container l-section">
        {stories.length ? (
          <div className="stories">
            {stories.map((s, i) => (
              <Link key={s.id} href={`/stories/${s.meta.slug}`} className="story">
                <Art kind="story" src={mediaUrl(s.cover_thumb?.url)} ratio={i === 0 ? "4 / 3" : "16 / 9"} />
                <span className="t-meta">{formatDate(s.published_on, locale)}</span>
                <span className="story__title">{s.title}</span>
                <span className="t-meta">{s.excerpt}</span>
              </Link>
            ))}
          </div>
        ) : <div className="c-empty"><p>{t("empty")}</p></div>}
      </div>
    </>
  );
}
