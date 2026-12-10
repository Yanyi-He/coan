/**
 * Runs inside the page (page.evaluate): every piece of text a reader can meet, in the interface
 * language only. Self-contained, because Playwright serialises the function into the browser.
 *
 * English pages: no Chinese characters or full-width punctuation anywhere, including hidden menus,
 * screen-reader text, alt/title/aria-label/placeholder, <option>, the page title and meta tags. The
 * one exception is a short label marked lang="zh…" (the language switch).
 *
 * Chinese pages: no run of three or more English words outside elements that say why it is there:
 * lang="en" (English learning material, a job title not yet translated) or translate="no" (a proper
 * noun, at most 80 characters, so the marker cannot hide a paragraph). Phrases on the static
 * allowlist (scripts/locale-allowlist.json) are proper nouns too. Code samples are skipped.
 * Attributes are short labels, so on Chinese pages any English word in one must be on the
 * allowlist ("Breadcrumb" in an aria-label fails; "AI" passes).
 */
export function probePurity(args: { locale: "en" | "zh"; phrases: string[]; words: string[] }): string[] {
  const { locale, phrases } = args;
  const words = new Set(args.words.map((w) => w.toLowerCase()));
  const HAN = /[\p{Script=Han}　-〿！-｠]/u;
  const RUN = /[A-Za-z][A-Za-z'’.-]*(?:[ \t,:;/&+-]+[A-Za-z][A-Za-z'’.-]*){2,}/;
  const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "CODE", "PRE", "KBD", "SAMP", "SVG"]);
  const MARKED_MAX = 80;
  const problems: string[] = [];

  const strip = (text: string) => phrases.reduce((t, p) => t.split(p).join(" "), text);

  const path = (el: Element | null) => {
    const parts: string[] = [];
    for (let n = el; n && n !== document.body && parts.length < 4; n = n.parentElement) {
      const cls = typeof n.className === "string" ? n.className.trim().split(/\s+/)[0] : "";
      parts.unshift(n.tagName.toLowerCase() + (n.id ? `#${n.id}` : cls ? `.${cls}` : ""));
    }
    return parts.join(" > ");
  };

  /** True when the element says why its text may be in another language. */
  const excused = (el: Element | null, text: string): boolean => {
    if (!el) return false;
    const tagged = el.closest("[lang]");
    const lang = tagged?.getAttribute("lang")?.toLowerCase() ?? "";
    if (tagged && tagged !== document.documentElement) {
      if (locale === "en" && lang.startsWith("zh")) return (tagged.textContent ?? "").trim().length <= 12;
      if (locale === "zh" && lang.startsWith("en")) return true;
    }
    const marked = el.closest('[translate="no"]');
    if (marked) return (marked.textContent ?? "").trim().length <= MARKED_MAX && text.trim().length <= MARKED_MAX;
    return false;
  };

  const wrong = (text: string) => (locale === "en" ? HAN.test(text) : RUN.test(strip(text)));
  const wrongLabel = (text: string) =>
    locale === "en"
      ? HAN.test(text)
      : (strip(text).match(/[A-Za-z]{2,}/g) ?? []).some((w) => !words.has(w.toLowerCase()) && !/^https?$/.test(w));

  const report = (where: string, text: string) => {
    const snippet = text.replace(/\s+/g, " ").trim().slice(0, 90);
    if (problems.length < 40) problems.push(`${where}: "${snippet}"`);
  };

  // Text nodes, hidden ones included (menus, dialogs and screen-reader text count)
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      for (let n = node.parentElement; n; n = n.parentElement) {
        if (SKIP_TAGS.has(n.tagName.toUpperCase())) return NodeFilter.FILTER_REJECT;
        if (n.tagName === "NEXTJS-PORTAL") return NodeFilter.FILTER_REJECT;
      }
      return node.textContent?.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.textContent ?? "";
    if (wrong(text) && !excused(node.parentElement, text)) report(path(node.parentElement), text);
  }

  // Attributes people read or hear
  for (const el of document.body.querySelectorAll("[alt],[title],[aria-label],[placeholder],[aria-description]")) {
    if (el.closest("svg") && !el.matches("svg")) continue;
    for (const attr of ["alt", "title", "aria-label", "placeholder", "aria-description"]) {
      const value = el.getAttribute(attr);
      if (value && wrongLabel(value) && !excused(el, value)) report(`${path(el)} [${attr}]`, value);
    }
  }
  for (const el of document.body.querySelectorAll("input[type=submit][value],input[type=button][value]")) {
    const value = el.getAttribute("value") ?? "";
    if (wrongLabel(value) && !excused(el, value)) report(`${path(el)} [value]`, value);
  }

  // The page as search engines and tabs show it
  if (wrong(document.title)) report("<title>", document.title);
  for (const meta of document.head.querySelectorAll('meta[name="description"],meta[property^="og:"],meta[name^="twitter:"]')) {
    const content = meta.getAttribute("content") ?? "";
    if (/^https?:\/\//.test(content)) continue;
    if (wrong(content)) report(`<meta ${meta.getAttribute("name") ?? meta.getAttribute("property")}>`, content);
  }
  const htmlLang = document.documentElement.lang.toLowerCase();
  if (!htmlLang.startsWith(locale)) report("<html lang>", htmlLang);

  return problems;
}
