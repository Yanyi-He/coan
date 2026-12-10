import { Fragment, type ReactNode } from "react";

// A run of Latin-script words: "beat about the bush", "c'est du gâteau", "OHIP"
const LATIN = /[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]*(?:[ ,]+[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]*)*/g;

/**
 * A Chinese explanation that quotes English (the expression being taught, an earlier form of it):
 * each quoted run is marked lang="en", so screen readers switch voice and the page states which
 * words are the English being studied.
 */
export function MarkEnglish({ text }: { text: string }): ReactNode {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(LATIN)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    out.push(<span key={at} lang="en">{m[0]}</span>);
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return <>{out.map((part, i) => <Fragment key={i}>{part}</Fragment>)}</>;
}
