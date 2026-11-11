/**
 * The COAN mark: a softened maple leaf carrying an "observer" symbol — two open arcs
 * and a dot. It stands for seeing clearly rather than depicting a literal eye.
 * Maple-red leaf with a white symbol; works on light and dark backgrounds.
 * Single-colour versions for print live in public/brand/mark-current.svg and mark-white.svg.
 * The parts are exported separately so the intro animation can move them.
 */
export const LEAF =
  "M47.50 0.50L57.00 17.25L66.50 13.00L61.50 39.75L75.50 30.50L78.50 35.75L93.00 33.00L88.25 48.50L94.50 52.00" +
  "L70.75 71.25L73.50 80.75L50.38 77.75L49.50 97.50L45.50 97.50L44.62 77.75L21.50 80.75L24.25 71.25L0.50 52.00" +
  "L6.75 48.50L2.00 33.00L16.50 35.75L19.50 30.50L33.50 39.75L28.50 13.00L38.00 17.25Z";
export const ARC_TOP =
  "M33.68 48.18A19.19 19.19 0 0 1 61.32 48.18A1.70 1.70 0 0 1 58.87 50.54A15.79 15.79 0 0 0 36.13 50.54A1.70 1.70 0 0 1 33.68 48.18Z";
export const ARC_BOTTOM =
  "M61.32 56.82A19.19 19.19 0 0 1 33.68 56.82A1.70 1.70 0 0 1 36.13 54.46A15.79 15.79 0 0 0 58.87 54.46A1.70 1.70 0 0 1 61.32 56.82Z";
export const PUPIL = { cx: 47.5, cy: 52.5, r: 3.4 };
export const MARK_VIEWBOX = "-1 -1 97 99.5";

export function LogoMark({ className, title }: { className?: string; title?: string }) {
  const a11y = title ? { role: "img", "aria-label": title } : { "aria-hidden": true };
  return (
    <svg className={className} viewBox={MARK_VIEWBOX} {...a11y}>
      <path fill="var(--maple-600)" stroke="var(--maple-600)" strokeWidth="2.6" strokeLinejoin="round" d={LEAF} />
      <path fill="#fff" d={ARC_TOP} />
      <path fill="#fff" d={ARC_BOTTOM} />
      <circle fill="#fff" cx={PUPIL.cx} cy={PUPIL.cy} r={PUPIL.r} />
    </svg>
  );
}

/** Line drawing of the mark, used very large as the footer and page-head watermark. */
export function LogoOutline({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox={MARK_VIEWBOX} aria-hidden="true" fill="none" stroke="currentColor">
      <path strokeWidth="1.1" strokeLinejoin="round" d={LEAF} />
      <path strokeWidth="1.1" d="M31.2 50.3a22.5 22.5 0 0 1 32.6 0M63.8 54.7a22.5 22.5 0 0 1-32.6 0" />
      <circle strokeWidth="1.1" cx={PUPIL.cx} cy={PUPIL.cy} r="4.6" />
    </svg>
  );
}

/**
 * The observer symbol as engraved contour lines: its two open arcs are scaled out from the
 * pupil in even geometric steps, so they read like ripples on a lake or the fine-line
 * work on a banknote. The gaps where the arcs end stay open at every size, as in the mark.
 * Coordinates are centred on the pupil; computed once when the module loads.
 */
function observerContours(rings: number, first: number, step: number): string {
  // The mark's arcs: radius 19.19, ends 13.82 either side of the pupil and 4.32 above/below it
  const [R, half, gap] = [19.19, 13.82, 4.32];
  const n = (v: number) => v.toFixed(1);
  let d = "";
  for (let k = 0; k < rings; k++) {
    const s = first * step ** k;
    const [r, x, y] = [R * s, half * s, gap * s];
    d += `M${n(-x)} ${n(-y)}A${n(r)} ${n(r)} 0 0 1 ${n(x)} ${n(-y)}`;
    d += `M${n(x)} ${n(y)}A${n(r)} ${n(r)} 0 0 1 ${n(-x)} ${n(y)}`;
  }
  return d;
}

const CONTOURS = observerContours(22, 3.2, 1.115);

/**
 * Page-heading pattern: the contour lines, centred just beyond the band's right edge so the
 * open ends of the arcs line up across the middle, fading out towards the title. Hairlines keep a constant pixel width at any size.
 */
export function LogoEngraving({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="-1180 -130 1440 260" preserveAspectRatio="xMaxYMid slice" aria-hidden="true" fill="none" stroke="currentColor">
      <path className="engraving__lines" d={CONTOURS} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
