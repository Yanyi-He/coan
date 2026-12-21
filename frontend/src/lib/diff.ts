/** Word-level difference between a résumé line and its rewrite; Chinese is compared character by character. */

export interface DiffPart {
  text: string;
  kind: "same" | "add" | "del";
}

const TOKEN = /\p{Script=Han}|[\p{L}\p{N}]+(?:(?:['’.\-+#/&]|(?<=\p{N}),(?=\p{N}))[\p{L}\p{N}+#]+)*[+#%]*|\s+|\S/gu;

export function diffWords(before: string, after: string): DiffPart[] {
  const a = before.match(TOKEN) ?? [];
  const b = after.match(TOKEN) ?? [];
  // Longest common subsequence. Lines are at most a few hundred characters, so the full table is fine.
  const table: Uint16Array[] = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i]![j] = a[i] === b[j] ? table[i + 1]![j + 1]! + 1 : Math.max(table[i + 1]![j]!, table[i]![j + 1]!);
    }
  }
  const parts: DiffPart[] = [];
  const push = (text: string, kind: DiffPart["kind"]) => {
    const last = parts.at(-1);
    if (last?.kind === kind) last.text += text;
    else parts.push({ text, kind });
  };
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      push(a[i]!, "same");
      i++;
      j++;
    } else if (j >= b.length || (i < a.length && table[i + 1]![j]! >= table[i]![j + 1]!)) {
      push(a[i++]!, "del");
    } else {
      push(b[j++]!, "add");
    }
  }
  return parts;
}

const letters = (text: string) => text.replace(/\s/g, "").length;

/** One side of the comparison. When little is shared, marks would cover the whole line, so there are none. */
export function sideOf(parts: DiffPart[], side: "before" | "after"): DiffPart[] {
  const mark = side === "before" ? "del" : "add";
  const shown = parts.filter((p) => p.kind === "same" || p.kind === mark);
  const same = shown.reduce((n, p) => n + (p.kind === "same" ? letters(p.text) : 0), 0);
  const total = shown.reduce((n, p) => n + letters(p.text), 0);
  if (total && same / total < 0.3) return [{ text: shown.map((p) => p.text).join(""), kind: "same" }];
  return shown;
}
