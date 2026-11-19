/** Shared geometry for the employment diagrams (CareerNetwork, ReviewPanelDiagram). */
export type Pt = [number, number];

/** A polyline with rounded corners, as SVG path data. */
export function railPath(pts: Pt[], r = 10): string {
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

