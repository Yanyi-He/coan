/**
 * Layout checks that run inside the page (passed to page.evaluate, so this function must not use
 * anything from outside its own body). Returns one line per problem:
 *
 * - overflow: the page scrolls sideways.
 * - covered: a visible control's centre, once scrolled into view, hits a different element
 *   (z-index stacking, an overlay, a sibling drawn on top).
 * - small: a control under 24×24px whose 24px square touches another control (WCAG 2.5.8);
 *   links inside running text are exempt.
 * - text: the text of two unrelated elements overlaps by more than 2px each way.
 *
 * With `scope` (a selector for an open menu or dialog), only what is inside it is checked: the page
 * underneath is covered on purpose.
 */
export function probeLayout(scope?: string): string[] {
  const root: Element = (scope && document.querySelector(scope)) || document.body;
  const problems: string[] = [];
  const vw = window.innerWidth;
  const vh = window.innerHeight;

  const describe = (el: Element) => {
    const parts: string[] = [];
    let node: Element | null = el;
    for (let i = 0; node && i < 3; i++, node = node.parentElement) {
      const cls = typeof node.className === "string" ? node.className.trim().split(/\s+/).slice(0, 2).join(".") : "";
      parts.unshift(node.tagName.toLowerCase() + (cls ? `.${cls}` : ""));
    }
    const text = (el.textContent ?? "").trim().replace(/\s+/g, " ").slice(0, 40);
    return `${parts.join(" > ")}${text ? ` "${text}"` : ""}`;
  };

  const visible = (el: Element) =>
    el.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true }) &&
    !el.closest("[aria-hidden='true'], [inert], .u-visually-hidden, nextjs-portal");

  // What can be seen of a box: clipped by every scrolling or clipping box from `from` upwards
  const clipRect = (r: DOMRect, from: Element | null): DOMRect | null => {
    let left = r.left, top = r.top, right = r.right, bottom = r.bottom;
    for (let a = from; a && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX !== "visible" || s.overflowY !== "visible" || s.clipPath !== "none") {
        const ar = a.getBoundingClientRect();
        left = Math.max(left, ar.left); top = Math.max(top, ar.top);
        right = Math.min(right, ar.right); bottom = Math.min(bottom, ar.bottom);
      }
      if (s.position === "fixed") break;
    }
    if (right - left < 1 || bottom - top < 1) return null;
    return new DOMRect(left, top, right - left, bottom - top);
  };

  // 1. Sideways scrolling
  const scrollW = document.documentElement.scrollWidth;
  if (scrollW > vw + 1) {
    const wide = [...document.body.querySelectorAll("*")]
      .filter((el) => visible(el) && el.getBoundingClientRect().right > vw + 1 && getComputedStyle(el).position !== "fixed")
      .filter((el) => !el.parentElement || el.parentElement.getBoundingClientRect().right <= vw + 1)
      .slice(0, 3)
      .map(describe);
    problems.push(`overflow: page is ${scrollW}px wide at ${vw}px (${wide.join("; ")})`);
  }

  const controls = [
    ...root.querySelectorAll<HTMLElement>("a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=menuitem], [role=tab]"),
  ].filter((el) => visible(el) && !(el as HTMLButtonElement).disabled);

  // 2. Controls covered by something else
  const fixedAncestor = (el: Element) => {
    for (let a: Element | null = el; a; a = a.parentElement) if (getComputedStyle(a).position === "fixed") return true;
    return false;
  };
  const startY = window.scrollY;
  for (const el of controls) {
    const box = el.getBoundingClientRect();
    if (box.width < 2 || box.height < 2) continue;
    if (!fixedAncestor(el)) window.scrollTo(0, Math.max(0, box.top + window.scrollY - vh / 2));
    // A link that wraps onto several lines is tested on its first line, not the gap between lines
    const pieces = el.getClientRects();
    const seen = clipRect(pieces.length > 1 ? pieces[0]! : el.getBoundingClientRect(), el.parentElement);
    if (!seen) continue; // scrolled out of its own scroller (carousels, tab strips): not covered
    const x = seen.left + seen.width / 2;
    const y = seen.top + seen.height / 2;
    if (x < 0 || y < 0 || x >= vw || y >= vh) continue;
    const hit = document.elementFromPoint(x, y);
    if (!hit || hit === el || el.contains(hit)) continue;
    if (hit.closest("nextjs-portal") || hit.tagName === "NEXTJS-PORTAL") continue;
    // A label (or the control's own wrapper) passing the click to it is fine
    if (hit instanceof HTMLLabelElement && (hit.control === el || hit.contains(el))) continue;
    if (hit.contains(el) && getComputedStyle(el).pointerEvents === "none") continue;
    problems.push(`covered: ${describe(el)} is under ${describe(hit)}`);
  }
  window.scrollTo(0, startY);

  // 3. Small targets that crowd their neighbours
  const inlineInText = (el: HTMLElement) => {
    if (el.tagName !== "A" || getComputedStyle(el).display !== "inline") return false;
    const parent = el.parentElement;
    return !!parent && [...parent.childNodes].some((n) => n !== el && n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim());
  };
  const boxes = controls.map((el) => ({ el, r: el.getBoundingClientRect() })).filter(({ r }) => r.width >= 2 && r.height >= 2);
  for (const { el, r } of boxes) {
    if (r.width >= 24 && r.height >= 24) continue;
    if (inlineInText(el) || el.matches("input[type=checkbox], input[type=radio]")) continue;
    // WCAG 2.5.8 "equivalent": the same choice is offered by full-size controls elsewhere on the page
    if (el.closest("[data-equivalent-control]")) continue;
    // Hit areas widened with ::after count (the header pills do this)
    const after = getComputedStyle(el, "::after");
    if (after.content !== "none" && after.position === "absolute") continue;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const crowded = boxes.find(
      (o) => o.el !== el && !o.el.contains(el) && !el.contains(o.el) &&
        o.r.left < cx + 12 && o.r.right > cx - 12 && o.r.top < cy + 12 && o.r.bottom > cy - 12,
    );
    if (crowded) problems.push(`small: ${describe(el)} is ${Math.round(r.width)}×${Math.round(r.height)}px next to ${describe(crowded.el)}`);
  }

  // 4. Overlapping text
  // Fixed bars sit over whatever scrolls beneath them; only text within the same layer is compared.
  type Run = { owner: Element; r: DOMRect; fixed: boolean };
  const fixedOwner = new Map<Element, boolean>();
  const fontSize = new Map<Element, number>();
  const runs: Run[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => ((n.textContent ?? "").trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
  });
  const range = document.createRange();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const owner = n.parentElement;
    if (!owner || !visible(owner) || owner.closest("script, style, noscript, svg, option")) continue;
    range.selectNodeContents(n);
    if (!fixedOwner.has(owner)) fixedOwner.set(owner, fixedAncestor(owner));
    if (!fontSize.has(owner)) fontSize.set(owner, parseFloat(getComputedStyle(owner).fontSize) || 16);
    const band = fontSize.get(owner)! * 0.75; // glyph body, not the line box: tight display leading is not an overlap
    for (const line of range.getClientRects()) {
      if (line.width <= 2 || line.height <= 2) continue;
      const mid = line.top + line.height / 2;
      const r = clipRect(new DOMRect(line.left, mid - band / 2, line.width, band), owner); // clamped lines are hidden
      if (r) runs.push({ owner, r, fixed: fixedOwner.get(owner)! });
    }
  }
  runs.sort((a, b) => a.r.top - b.r.top);
  const reported = new Set<string>();
  for (let i = 0; i < runs.length; i++) {
    const a = runs[i]!;
    for (let j = i + 1; j < runs.length && runs[j]!.r.top < a.r.bottom - 2; j++) {
      const b = runs[j]!;
      if (a.fixed !== b.fixed || a.owner === b.owner || a.owner.contains(b.owner) || b.owner.contains(a.owner)) continue;
      const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      if (w <= 2 || h <= 2) continue;
      const key = `${describe(a.owner)} | ${describe(b.owner)}`;
      if (reported.has(key)) continue;
      reported.add(key);
      problems.push(`text: ${describe(a.owner)} overlaps ${describe(b.owner)}`);
    }
  }

  return problems;
}
