import Image from "next/image";
import { getLocale, getTranslations } from "next-intl/server";

import { TREE_EVENT } from "@/content/community-events";
import { text } from "@/content/resources";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";

export async function PlantingFeature({ home = false }: { home?: boolean }) {
  const [locale, t] = await Promise.all([getLocale(), getTranslations("events.editorial")]);
  return (
    <article className={`event-feature${home ? " home-tree" : ""}`} data-scroll-story>
      <Link className="event-feature__image" href={`/events/${TREE_EVENT.slug}`} aria-label={text(TREE_EVENT.title, locale)}>
        <Image src="/images/community/planting-2026-hands.jpg" alt={text(TREE_EVENT.photos[1]!.alt, locale)}
          fill priority={!home} sizes="(max-width: 680px) 100vw, 60vw" />
      </Link>
      <div className="event-feature__body">
        <div className="event-feature__date"><time dateTime={TREE_EVENT.date}>{formatDate(`${TREE_EVENT.date}T12:00:00-04:00`, locale)}</time><span>· {t("recap")}</span></div>
        <h2><Link href={`/events/${TREE_EVENT.slug}`} style={{ textDecoration: "none" }}>{text(TREE_EVENT.title, locale)}</Link></h2>
        <p>{text(TREE_EVENT.summary, locale)}</p>
        <Link className="text-link" href={`/events/${TREE_EVENT.slug}`}>{t("readStory")}</Link>
      </div>
    </article>
  );
}
