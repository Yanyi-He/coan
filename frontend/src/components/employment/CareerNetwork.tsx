import { getTranslations } from "next-intl/server";

import { LogoMark } from "@/components/brand/Logo";
import { JOB_SOURCES } from "@/content/resources";
import { Link } from "@/i18n/navigation";

/**
 * The employment network: industries along the top, COAN in the middle, and the places it
 * connects people to around it (job boards, the careers forum, networking events, the
 * assistant, mentors). Drawn after Stripe's integration diagrams: dotted rails, small
 * labelled nodes, and light travelling along the rails.
 *
 * Nodes are HTML (so labels stay readable and link like links); the rails are one SVG in
 * the same coordinate space. There are two layouts, wide and narrow, each with its own
 * coordinates. Hovering or focusing a node lights its rails (CSS :has, no JavaScript).
 */

type Pt = [number, number];
type Layout = { w: number; h: number; at: Record<string, Pt>; rails: { chain: string; pts: Pt[]; delay: number }[] };

const SECTORS = ["tech", "finance", "health", "trades", "education", "business"] as const;
const ACCENTS = ["#e8787f", "#7cc4d6", "#ffd27a"];

const WIDE: Layout = {
  w: 1000,
  h: 520,
  at: {
    tray: [500, 62],
    assistant: [330, 170],
    events: [670, 170],
    core: [500, 272],
    boards: [292, 304],
    boardTiles: [104, 304],
    forum: [708, 304],
    peers: [900, 304],
    mentorship: [500, 398],
    mentor: [446, 474],
    mentee: [554, 474],
    ghostL: [362, 474],
    ghostR: [638, 474],
  },
  rails: [
    { chain: "tray assistant", pts: [[330, 62], [330, 170]], delay: 0 },
    { chain: "assistant", pts: [[330, 170], [330, 248], [500, 248]], delay: 0.9 },
    { chain: "tray events", pts: [[670, 62], [670, 170]], delay: 0.4 },
    { chain: "events", pts: [[670, 170], [670, 248], [500, 248]], delay: 1.3 },
    { chain: "boards", pts: [[104, 304], [500, 304]], delay: 0.2 },
    { chain: "forum", pts: [[500, 304], [900, 304]], delay: 1.6 },
    { chain: "mentorship", pts: [[500, 272], [500, 398]], delay: 0.7 },
    { chain: "mentorship", pts: [[500, 398], [500, 436], [446, 436], [446, 474]], delay: 1.9 },
    { chain: "mentorship", pts: [[500, 398], [500, 436], [554, 436], [554, 474]], delay: 2.1 },
    { chain: "ghost", pts: [[446, 436], [362, 436], [362, 474]], delay: 0 },
    { chain: "ghost", pts: [[554, 436], [638, 436], [638, 474]], delay: 0 },
  ],
};

const NARROW: Layout = {
  w: 360,
  h: 760,
  at: {
    tray: [180, 70],
    assistant: [92, 178],
    events: [268, 178],
    core: [180, 290],
    boards: [92, 400],
    boardTiles: [92, 486],
    forum: [268, 400],
    peers: [268, 486],
    mentorship: [180, 604],
    mentor: [128, 690],
    mentee: [232, 690],
    ghostL: [40, 690],
    ghostR: [320, 690],
  },
  rails: [
    { chain: "tray assistant", pts: [[92, 70], [92, 178]], delay: 0 },
    { chain: "assistant", pts: [[92, 178], [92, 266], [180, 266]], delay: 0.9 },
    { chain: "tray events", pts: [[268, 70], [268, 178]], delay: 0.4 },
    { chain: "events", pts: [[268, 178], [268, 266], [180, 266]], delay: 1.3 },
    { chain: "boards", pts: [[92, 486], [92, 400], [92, 340], [180, 340], [180, 290]], delay: 0.2 },
    { chain: "forum", pts: [[180, 290], [180, 340], [268, 340], [268, 400], [268, 486]], delay: 1.6 },
    { chain: "mentorship", pts: [[180, 290], [180, 604]], delay: 0.7 },
    { chain: "mentorship", pts: [[180, 604], [180, 648], [128, 648], [128, 690]], delay: 1.9 },
    { chain: "mentorship", pts: [[180, 604], [180, 648], [232, 648], [232, 690]], delay: 2.1 },
    { chain: "ghost", pts: [[128, 648], [40, 648], [40, 690]], delay: 0 },
    { chain: "ghost", pts: [[232, 648], [320, 648], [320, 690]], delay: 0 },
  ],
};

/** A polyline with rounded corners, as SVG path data. */
function railPath(pts: Pt[], r = 10): string {
  const [first, ...rest] = pts;
  if (!first) return "";
  let d = `M${first[0]} ${first[1]}`;
  let prev = first;
  rest.forEach(([x, y], i) => {
    const next = rest[i + 1];
    if (!next) {
      d += ` L${x} ${y}`;
      return;
    }
    const [px, py] = prev;
    const inLen = Math.hypot(x - px, y - py);
    const outLen = Math.hypot(next[0] - x, next[1] - y);
    const k = Math.min(r, inLen / 2, outLen / 2);
    const ax = x - ((x - px) / inLen) * k;
    const ay = y - ((y - py) / inLen) * k;
    const bx = x + ((next[0] - x) / outLen) * k;
    const by = y + ((next[1] - y) / outLen) * k;
    d += ` L${ax} ${ay} Q${x} ${y} ${bx} ${by}`;
    prev = [x, y];
  });
  return d;
}

function Rails({ layout, className }: { layout: Layout; className: string }) {
  return (
    <svg className={`net__rails ${className}`} viewBox={`0 0 ${layout.w} ${layout.h}`} preserveAspectRatio="none" aria-hidden="true">
      {layout.rails.map((r, i) => {
        const d = railPath(r.pts);
        return (
          <g key={i} className="net__rail" data-chain={r.chain}>
            <path className="net__line" d={d} />
            {r.chain !== "ghost" ? (
              <path className="net__pulse" d={d} pathLength={1} style={{ ["--delay" as string]: `${r.delay}s` }} />
            ) : null}
          </g>
        );
      })}
    </svg>
  );
}

/** CSS custom properties that place a node in both layouts (as percentages). */
function place(key: string): React.CSSProperties {
  const [wx, wy] = WIDE.at[key] ?? [0, 0];
  const [nx, ny] = NARROW.at[key] ?? [0, 0];
  return {
    ["--x" as string]: `${(wx / WIDE.w) * 100}%`,
    ["--y" as string]: `${(wy / WIDE.h) * 100}%`,
    ["--nx" as string]: `${(nx / NARROW.w) * 100}%`,
    ["--ny" as string]: `${(ny / NARROW.h) * 100}%`,
  };
}

function Person() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="net__person">
      <circle cx="10" cy="10" r="7.25" />
      <circle cx="10" cy="10" r="2.4" />
    </svg>
  );
}

export async function CareerNetwork() {
  const t = await getTranslations("employment.network");
  const pill = (key: string, href: string) => (
    <Link className="net__node net__pill" data-node={key} href={href} style={place(key)}>
      {t(key)}
    </Link>
  );

  return (
    <section className="community-section net-section" aria-labelledby="network-h">
      <div className="section-row">
        <h2 id="network-h" className="t-h2">{t("title")}</h2>
      </div>
      <nav className="net" aria-labelledby="network-h">
        <div className="net__grid" aria-hidden="true" />
        <Rails layout={WIDE} className="net__rails--wide" />
        <Rails layout={NARROW} className="net__rails--narrow" />

        <ul className="net__node net__tray" data-node="tray" style={place("tray")} aria-label={t("sectors")}>
          {SECTORS.map((s) => (
            <li key={s}>{t(`sector.${s}`)}</li>
          ))}
          <li className="net__ghost" aria-hidden="true" />
        </ul>

        {pill("assistant", "/assistant")}
        {pill("events", "/events?category=networking")}
        <a className="net__node net__pill" data-node="boards" href="#sources-h" style={place("boards")}>
          {t("boards")}
        </a>
        {pill("forum", "/forum/c/careers")}
        {pill("mentorship", "/mentorship")}

        <Link className="net__node net__core" data-node="core" href="/about" style={place("core")} aria-label={t("core")}>
          <LogoMark className="net__mark" />
          <span aria-hidden="true">COAN</span>
        </Link>

        <ul className="net__node net__tiles" data-node="boards" style={place("boardTiles")} aria-label={t("boards")}>
          {JOB_SOURCES.map((s, i) => (
            <li key={s.name}>
              <a href={s.url} target="_blank" rel="noopener noreferrer" title={s.name} style={{ ["--accent" as string]: ACCENTS[i % ACCENTS.length] }}>
                <span aria-hidden="true">{(s.name.match(/[A-Z]/g) ?? [s.name[0]]).join("").slice(0, 2)}</span>
                <span className="u-visually-hidden">{s.name}</span>
              </a>
            </li>
          ))}
          {Array.from({ length: Math.max(0, 6 - JOB_SOURCES.length) }, (_, i) => (
            <li key={`ghost-${i}`} className="net__ghost" aria-hidden="true" />
          ))}
        </ul>

        <Link className="net__node net__peers" data-node="forum" href="/forum/c/careers" style={place("peers")}>
          <span className="net__people" aria-hidden="true"><Person /><Person /><Person /></span>
          {t("peers")}
        </Link>

        <Link className="net__node net__leafnode" data-node="mentorship" href="/mentorship/people?role=mentor" style={place("mentor")}>
          <Person />
          {t("mentor")}
        </Link>
        <Link className="net__node net__leafnode" data-node="mentorship" href="/mentorship/people?role=mentee" style={place("mentee")}>
          <Person />
          {t("mentee")}
        </Link>
        <span className="net__node net__leafnode net__ghost" style={place("ghostL")} aria-hidden="true" />
        <span className="net__node net__leafnode net__ghost" style={place("ghostR")} aria-hidden="true" />
      </nav>
    </section>
  );
}
