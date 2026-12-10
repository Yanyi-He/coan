import Image from "next/image";
import { getTranslations } from "next-intl/server";

import { TREE_EVENT } from "@/content/community-events";
import { text } from "@/content/resources";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { PageHead } from "@/components/ui/PageHead";

export async function PlantingStory({ locale }: { locale: string }) {
  const [t, te] = await Promise.all([getTranslations("events.editorial"), getTranslations("events")]);
  return (
    <>
      <PageHead title={text(TREE_EVENT.title, locale)} lead={text(TREE_EVENT.summary, locale)}
        crumbs={<Link href="/events">{te("title")}</Link>}
        actions={<Link className="c-btn c-btn--primary" href="/volunteer">{t("joinNext")}</Link>} />
      <article className="l-container community-section">
        <div className="event-gallery">
          <figure data-scroll-story>
            <div className="event-gallery__image"><Image src={TREE_EVENT.photos[0]!.src} alt={text(TREE_EVENT.photos[0]!.alt, locale)} fill priority sizes="100vw" /></div>
            <figcaption>{t("photoCredit")} · {formatDate(`${TREE_EVENT.date}T12:00:00-04:00`, locale)}</figcaption>
          </figure>
        </div>
        <div className="article-intro" data-scroll-story>
          <dl className="article-intro__facts">
            <div><dt>{te("when")}</dt><dd>{formatDate(`${TREE_EVENT.date}T12:00:00-04:00`, locale)}</dd></div>
            <div><dt>{t("organizer")}</dt><dd translate="no"><a href={TREE_EVENT.organizerUrl} target="_blank" rel="noopener noreferrer">{TREE_EVENT.organizer}</a></dd></div>
            <div><dt>{t("programme")}</dt><dd>{t("programmeName")}</dd></div>
            <div><dt>{t("nextDate")}</dt><dd><Link href="/events">{te("title")}</Link></dd></div>
          </dl>
          <div className="article-intro__body">{TREE_EVENT.paragraphs.map((p) => <p key={p.en}>{text(p, locale)}</p>)}</div>
        </div>
        <h2 className="t-h2" style={{ marginBottom: 24 }}>{t("gallery")}</h2>
        <div className="event-gallery" data-scroll-story>
          {TREE_EVENT.photos.slice(1).map((p) => (
            <figure key={p.src} style={{ gridColumn: "auto" }}>
              <div className="event-gallery__image" style={{ aspectRatio: "4 / 3" }}><Image src={p.src} alt={text(p.alt, locale)} fill sizes="(max-width: 680px) 100vw, 50vw" /></div>
              <figcaption>{text(p.alt, locale)}</figcaption>
            </figure>
          ))}
        </div>
        <section className="event-archive" data-scroll-story>
          <figure style={{ margin: 0 }}>
            <div className="event-archive__photo"><Image src="/images/community/planting-2025.jpg" alt={t("photo2025")} fill sizes="(max-width: 680px) 100vw, 50vw" /></div>
            <figcaption className="source-note" style={{ marginTop: 9 }}>{t("photo2025")}</figcaption>
          </figure>
          <div className="event-archive__copy"><h2>{t("archiveTitle")}</h2><p>{t("archiveBody")}</p><Link className="c-btn c-btn--action" href="/volunteer">{t("joinNext")}</Link></div>
        </section>
      </article>
    </>
  );
}
