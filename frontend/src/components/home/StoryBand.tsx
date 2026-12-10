import Image from "next/image";
import { getTranslations } from "next-intl/server";

import { Icon, type IconName } from "@/components/ui/Icon";
import { TREE_EVENT } from "@/content/community-events";
import { Link } from "@/i18n/navigation";

const COLUMNS: { key: "events" | "volunteer" | "stories"; icon: IconName; href: string }[] = [
  { key: "events", icon: "calendar", href: "/events" },
  { key: "volunteer", icon: "sprout", href: "/volunteer" },
  { key: "stories", icon: "book", href: "/stories" },
];

/**
 * Community in person: a two-tone heading, three icon columns (each one two-tone sentence and a
 * link), then a line quoted from our own published planting-day story beside its photograph.
 * The quote is COAN's story text, not a testimonial.
 */
export async function StoryBand() {
  const t = await getTranslations("home.stories");
  const href = `/events/${TREE_EVENT.slug}`;
  return (
    <section className="home-section story-band guides" data-scene="light" aria-labelledby="stories-h">
      <div className="g-wrap">
        <h2 id="stories-h" className="t-duo" data-rise>
          {t("lead")} <span className="t-duo__rest">{t("rest")}</span>
        </h2>
        <ul className="tri">
          {COLUMNS.map((c, i) => (
            <li key={c.key} data-rise style={{ ["--i" as string]: i }}>
              <span className="icon-tile"><Icon name={c.icon} size={22} /></span>
              <p className="t-duo-sm">
                <b>{t(`${c.key}.strong`)}</b> {t(`${c.key}.rest`)}
              </p>
              <Link className="c-link-arrow" href={c.href}>{t(`${c.key}.cta`)}</Link>
            </li>
          ))}
        </ul>
        <figure className="story-quote" data-rise>
          <Link className="story-quote__media" href={href} tabIndex={-1} aria-hidden="true">
            <Image src={TREE_EVENT.photos[2]!.src} alt="" fill sizes="(max-width: 900px) 100vw, 40vw" />
          </Link>
          <div className="story-quote__body">
            <blockquote>
              <p>{t("quote")}</p>
            </blockquote>
            <figcaption>
              <span>{t("cite")}</span>
              <Link className="c-link-arrow" href={href}>{t("read")}</Link>
            </figcaption>
          </div>
        </figure>
      </div>
    </section>
  );
}
