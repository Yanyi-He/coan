import { getTranslations } from "next-intl/server";

import { type Pt, railPath } from "./rails";

/**
 * The résumé review panel, drawn like the career network: a résumé in the middle, six seats
 * around it (four AI reviewers as rings, two rule-based checks as squares), all feeding a chair
 * who produces the revised draft. Hovering or focusing a seat lights its rail and the résumé
 * lines it reads (CSS :has, no JavaScript); light travels along the rails unless reduced motion
 * is on. A visually hidden list gives the same information to screen readers.
 */

const SEATS = ["hr", "hm", "peer", "coach", "ats", "writing"] as const;
type Seat = (typeof SEATS)[number];
const CODE_SEATS: Seat[] = ["ats", "writing"];

// Which résumé lines each seat reads (by line index on the sheet)
const LINES: { w: number; by: Seat[] }[] = [
  { w: 46, by: ["hr", "ats"] },
  { w: 82, by: ["hr", "writing"] },
  { w: 74, by: ["hm", "peer"] },
  { w: 88, by: ["hm", "writing"] },
  { w: 66, by: ["coach"] },
  { w: 80, by: ["ats", "peer"] },
  { w: 58, by: ["coach", "hr"] },
];

type Layout = { w: number; h: number; at: Record<string, Pt>; rails: { chain: string; pts: Pt[]; delay: number }[] };

const WIDE: Layout = {
  w: 1000,
  h: 470,
  at: {
    hr: [170, 90], hm: [170, 210], peer: [170, 330],
    coach: [830, 90], ats: [830, 210], writing: [830, 330],
    sheet: [500, 200], chair: [500, 400], final: [700, 400],
  },  // prettier-ignore
  rails: [
    { chain: "hr", pts: [[250, 90], [360, 90], [360, 200], [420, 200]], delay: 0 },
    { chain: "hm", pts: [[250, 210], [360, 210], [360, 200], [420, 200]], delay: 0.5 },
    { chain: "peer", pts: [[250, 330], [360, 330], [360, 200], [420, 200]], delay: 1 },
    { chain: "coach", pts: [[750, 90], [640, 90], [640, 200], [580, 200]], delay: 0.25 },
    { chain: "ats", pts: [[750, 210], [640, 210], [640, 200], [580, 200]], delay: 0.75 },
    { chain: "writing", pts: [[750, 330], [640, 330], [640, 200], [580, 200]], delay: 1.25 },
    { chain: "chair", pts: [[500, 318], [500, 372]], delay: 1.8 },
    { chain: "chair", pts: [[548, 400], [632, 400]], delay: 2.3 },
  ],
};

const NARROW: Layout = {
  w: 360,
  h: 740,
  at: {
    hr: [92, 46], hm: [268, 46], peer: [92, 126],
    coach: [268, 126], ats: [92, 206], writing: [268, 206],
    sheet: [180, 400], chair: [180, 590], final: [180, 676],
  },  // prettier-ignore
  rails: [
    { chain: "hr", pts: [[92, 66], [92, 90], [180, 90], [180, 270]], delay: 0 },
    { chain: "hm", pts: [[268, 66], [268, 90], [180, 90], [180, 270]], delay: 0.5 },
    { chain: "peer", pts: [[92, 146], [92, 168], [180, 168], [180, 270]], delay: 1 },
    { chain: "coach", pts: [[268, 146], [268, 168], [180, 168], [180, 270]], delay: 0.25 },
    { chain: "ats", pts: [[92, 226], [92, 248], [180, 248], [180, 270]], delay: 0.75 },
    { chain: "writing", pts: [[268, 226], [268, 248], [180, 248], [180, 270]], delay: 1.25 },
    { chain: "chair", pts: [[180, 520], [180, 566]], delay: 1.8 },
    { chain: "chair", pts: [[180, 614], [180, 652]], delay: 2.3 },
  ],
};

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

function Rails({ layout, className }: { layout: Layout; className: string }) {
  return (
    <svg className={`rp__rails ${className}`} viewBox={`0 0 ${layout.w} ${layout.h}`} preserveAspectRatio="none" aria-hidden="true">
      {layout.rails.map((r, i) => {
        const d = railPath(r.pts);
        return (
          <g key={i} className="rp__rail" data-chain={r.chain}>
            <path className="rp__path" d={d} />
            <path className="rp__pulse" d={d} pathLength={1} style={{ ["--delay" as string]: `${r.delay}s` }} />
          </g>
        );
      })}
    </svg>
  );
}

/** A ring with a dot (AI reviewer) or a square with a dot (rule-based check). */
function SeatMark({ code }: { code: boolean }) {
  return (
    <svg className="rp__mark" viewBox="0 0 20 20" aria-hidden="true">
      {code ? <rect x="3" y="3" width="14" height="14" rx="3" /> : <circle cx="10" cy="10" r="7" />}
      <circle cx="10" cy="10" r="2.4" />
    </svg>
  );
}

export async function ReviewPanelDiagram({ headingId }: { headingId?: string }) {
  const t = await getTranslations("employment.panel");
  const focus = (seat: Seat) => (t.raw(`focus.${seat}`) as string[]) ?? [];
  return (
    <figure className="rp" aria-labelledby={headingId}>
      <div className="rp__grid" aria-hidden="true" />
      <Rails layout={WIDE} className="rp__rails--wide" />
      <Rails layout={NARROW} className="rp__rails--narrow" />

      {SEATS.map((seat) => {
        const code = CODE_SEATS.includes(seat);
        return (
          <div
            key={seat}
            className={`rp__node rp__seat${code ? " rp__seat--code" : ""}`}
            data-seat={seat}
            style={place(seat)}
            tabIndex={0}
            role="img"
            aria-label={`${t(`seats.${seat}`)} (${t(code ? "codeSeat" : "modelSeat")}): ${focus(seat).join(", ")}`}
          >
            <SeatMark code={code} />
            <span className="rp__name" aria-hidden="true">{t(`seats.${seat}`)}</span>
            <span className="rp__tags" aria-hidden="true">
              {focus(seat).map((f) => <i key={f}>{f}</i>)}
            </span>
          </div>
        );
      })}

      <div className="rp__node rp__sheet" style={place("sheet")} aria-hidden="true">
        <span className="rp__sheet-title">{t("resume")}</span>
        {LINES.map((line, i) => (
          <span key={i} className="rp__line" data-by={line.by.join(" ")} style={{ ["--w" as string]: `${line.w}%` }} />
        ))}
      </div>
      <div className="rp__node rp__chair" style={place("chair")} aria-hidden="true">
        <SeatMark code={false} />
        {t("chair")}
      </div>
      <div className="rp__node rp__final" style={place("final")} aria-hidden="true">
        <span className="rp__final-lines"><i /><i /><i /></span>
        {t("final")}
      </div>

      <figcaption className="u-visually-hidden">
        <p>{t("listTitle")}</p>
        <ul>
          {SEATS.map((seat) => (
            <li key={seat}>
              {t(`seats.${seat}`)} ({t(CODE_SEATS.includes(seat) ? "codeSeat" : "modelSeat")}): {focus(seat).join(", ")}
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}
