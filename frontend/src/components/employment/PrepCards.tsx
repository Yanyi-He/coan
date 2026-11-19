import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

// Résumé lines (y, width) on the left sheet and posting lines on the right; the marked rows
// are the ones that end up matched and highlighted.
const RESUME = [[50, 72], [64, 60], [78, 68], [92, 52], [106, 70], [120, 44]] as const;
const POSTING = [[50, 70], [64, 56], [78, 66], [92, 60], [106, 50], [120, 64]] as const;
const MATCHES: [number, number][] = [[1, 0], [3, 2], [4, 4]];

// People as plain marks: a dot inside a ring, like the pupil of the COAN mark
const PEOPLE: [number, number, number][] = [
  [140, 80, 1.3], [52, 42, 1], [228, 36, 1], [60, 124, 1], [222, 122, 1], [140, 20, 0.8],
];
const TIES: [number, number][] = [[0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [1, 3], [2, 4], [1, 5]];

/**
 * "Before your next application": three cards with small symbolic drawings that respond to
 * hover (styles in community.css, .prep-*). All drawn as inline SVG/HTML, no images.
 */
export async function PrepCards() {
  const t = await getTranslations("employment");
  const flow = ["flowAsk", "flowSearch", "flowCheck", "flowCite"] as const;
  return (
    <div className="prep-grid">
      <Link className="day-card prep-card prep-card--resume" href="/assistant/career">
        <div className="prep-art" aria-hidden="true">
          <svg className="prep-match" viewBox="0 0 280 160">
            <g className="prep-sheet prep-sheet--resume">
              <rect x="20" y="14" width="100" height="132" rx="6" />
              <rect className="prep-sheet__head" x="34" y="28" width="46" height="6" rx="3" />
              {RESUME.map(([y, w], i) => <rect key={i} className="prep-sheet__line" x="34" y={y} width={w} height="5" rx="2.5" />)}
              {MATCHES.map(([r], i) => (
                <rect key={i} className="prep-sheet__mark" style={{ ["--i" as string]: i }} x="32" y={RESUME[r]![0] - 2} width={RESUME[r]![1] + 4} height="9" rx="3" />
              ))}
            </g>
            <g className="prep-sheet prep-sheet--posting">
              <rect x="160" y="14" width="100" height="132" rx="6" />
              <rect className="prep-sheet__badge" x="174" y="26" width="10" height="10" rx="2" />
              <rect className="prep-sheet__head" x="190" y="28" width="48" height="6" rx="3" />
              {POSTING.map(([y, w], i) => <rect key={i} className="prep-sheet__line" x="174" y={y} width={w} height="5" rx="2.5" />)}
              {MATCHES.map(([, p], i) => (
                <rect key={i} className="prep-sheet__mark" style={{ ["--i" as string]: i }} x="172" y={POSTING[p]![0] - 2} width={POSTING[p]![1] + 4} height="9" rx="3" />
              ))}
            </g>
            {MATCHES.map(([r, p], i) => {
              const [y1, y2] = [RESUME[r]![0] + 2.5, POSTING[p]![0] + 2.5];
              return <path key={i} className="prep-match__link" style={{ ["--i" as string]: i }} d={`M120 ${y1} C140 ${y1} 140 ${y2} 160 ${y2}`} pathLength={1} />;
            })}
          </svg>
        </div>
        <h3>{t("prepResumeTitle")}</h3>
      </Link>

      <Link className="day-card prep-card prep-card--agent" href="/assistant/settlement">
        <div className="prep-art" aria-hidden="true">
          <ol className="prep-flow">
            {flow.map((key, i) => (
              <li key={key} style={{ ["--i" as string]: i }}>
                <span>{t(key)}</span>
              </li>
            ))}
          </ol>
          <span className="prep-flow__pulse" />
        </div>
        <h3>{t("prepAgentTitle")}</h3>
      </Link>

      <Link className="day-card prep-card prep-card--network" href="/events?category=networking">
        <div className="prep-art" aria-hidden="true">
          <svg className="prep-net" viewBox="0 0 280 160">
            {TIES.map(([a, b], i) => (
              <line key={i} x1={PEOPLE[a]![0]} y1={PEOPLE[a]![1]} x2={PEOPLE[b]![0]} y2={PEOPLE[b]![1]} />
            ))}
            {PEOPLE.map(([x, y, s], i) => (
              <g key={i} className={i === 0 ? "prep-net__node prep-net__node--hub" : "prep-net__node"} style={{ ["--i" as string]: i }}>
                <circle className="prep-net__ring" cx={x} cy={y} r={11 * s} />
                <circle className="prep-net__dot" cx={x} cy={y} r={4.2 * s} />
              </g>
            ))}
          </svg>
        </div>
        <h3>{t("prepNetworkTitle")}</h3>
      </Link>
    </div>
  );
}
