import Image from "next/image";
import { getTranslations } from "next-intl/server";

import { Icon, type IconName } from "@/components/ui/Icon";
import { Link } from "@/i18n/navigation";

import { OpenChatButton } from "./OpenChatButton";

/**
 * The assistant hub's opening: the COAN assistant in the middle, with lines to the specialists and the
 * parts of the site it points people to. Every tile is a link; the lines and the lights running along
 * them are decoration, still when the visitor prefers reduced motion.
 *
 * Coordinates share one 640 × 440 box: the SVG draws the lines, the tiles sit at the same points in
 * percent, so both scale together.
 */
const W = 640;
const H = 440;
const CENTRE = { x: 320, y: 220 };
const LEFT = 76;
const RIGHT = 564;
const ROWS = [74, 220, 366] as const;

const NODES: { key: "settlement" | "career" | "language" | "jobs" | "mentors" | "events"; href: string; icon: IconName; x: number; y: number }[] = [
  { key: "settlement", href: "/assistant/settlement", icon: "pin", x: LEFT, y: ROWS[0] },
  { key: "career", href: "/assistant/career", icon: "doc", x: LEFT, y: ROWS[1] },
  { key: "language", href: "/assistant/language", icon: "globe", x: LEFT, y: ROWS[2] },
  { key: "jobs", href: "/employment/jobs", icon: "briefcase", x: RIGHT, y: ROWS[0] },
  { key: "mentors", href: "/mentorship/people", icon: "compass", x: RIGHT, y: ROWS[1] },
  { key: "events", href: "/events", icon: "calendar", x: RIGHT, y: ROWS[2] },
];

/** Out from the centre, a rounded corner, then along to the tile. */
function route(x: number, y: number) {
  const side = Math.sign(x - CENTRE.x);
  const bend = CENTRE.x + side * 122;
  if (y === CENTRE.y) return `M${CENTRE.x} ${CENTRE.y}H${x}`;
  const down = Math.sign(y - CENTRE.y);
  const r = 18;
  return [
    `M${CENTRE.x} ${CENTRE.y}`,
    `H${bend - side * r}`,
    `Q${bend} ${CENTRE.y} ${bend} ${CENTRE.y + down * r}`,
    `V${y - down * r}`,
    `Q${bend} ${y} ${bend + side * r} ${y}`,
    `H${x}`,
  ].join("");
}

const percent = (value: number, of: number) => `${((value / of) * 100).toFixed(3)}%`;

export async function AssistantMap() {
  const t = await getTranslations("assistant.hub");
  return (
    <section className="guides assistant-map" aria-labelledby="assistant-map-h">
      <div className="l-container assistant-map__grid">
        <div className="assistant-map__text">
          <h2 id="assistant-map-h" className="t-duo">
            {t("map.title")} <span className="t-duo__rest">{t("map.rest")}</span>
          </h2>
          <div className="assistant-map__actions">
            <OpenChatButton>{t("map.ask")}</OpenChatButton>
            <Link className="c-link-arrow" href="/assistant/how-it-works">{t("howItWorks")}</Link>
          </div>
        </div>
        <div className="assistant-map__board">
          <svg className="assistant-map__lines" viewBox={`0 0 ${W} ${H}`} aria-hidden="true" fill="none">
            {NODES.map(({ key, x, y }) => (
              <path key={key} className="assistant-map__line" d={route(x, y)} />
            ))}
            {NODES.map(({ key, x, y }, i) => (
              <path
                key={key}
                className="assistant-map__light"
                d={route(x, y)}
                pathLength={100}
                style={{ animationDelay: `${i * -1.35}s` }}
              />
            ))}
          </svg>
          <span className="assistant-map__centre">
            <Image src="/images/coan/assistant/avatar-192.webp" alt="" width={96} height={96} />
          </span>
          <ul className="assistant-map__nodes" aria-label={t("map.places")}>
            {NODES.map(({ key, href, icon, x, y }) => (
              <li key={key} style={{ left: percent(x, W), top: percent(y, H) }}>
                <Link className="assistant-map__node" href={href}>
                  <span className="assistant-map__tile"><Icon name={icon} size={24} /></span>
                  <span className="assistant-map__label">{t(`map.nodes.${key}`)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
