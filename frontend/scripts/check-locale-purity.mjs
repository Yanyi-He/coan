#!/usr/bin/env node
/**
 * One language per interface (runs in CI with check:i18n):
 *  1. no value in en.json contains Chinese characters or full-width punctuation;
 *  2. every Latin-script word in zh.json is a proper noun or abbreviation listed in
 *     scripts/locale-allowlist.json (ICU syntax, {placeholders} and tags are ignored).
 * Pages are checked end to end by e2e/locale-purity.spec.ts.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";

const root = new URL("..", import.meta.url).pathname;
const load = (name) => JSON.parse(readFileSync(join(root, name), "utf8"));
const en = load("messages/en.json");
const zh = load("messages/zh.json");
const allow = load("scripts/locale-allowlist.json");
const words = new Set(allow.words);

function* strings(obj, prefix = "") {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") yield [key, v];
    else if (Array.isArray(v)) for (const [i, item] of v.entries()) yield* strings({ [i]: item }, key);
    else if (v && typeof v === "object") yield* strings(v, key);
  }
}

/** Drop ICU message syntax, placeholders, tags and links so only the words a reader sees remain. */
function visibleText(s) {
  return s
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/<\/?\w+>/g, " ")
    .replace(/\{\s*\w+\s*,\s*(?:plural|select|selectordinal)\s*,/g, "{")
    .replace(/(?:=\d+|\b(?:zero|one|two|few|many|other))\s*\{/g, "{")
    .replace(/\{\s*\w+\s*\}/g, " ")
    .replace(/[{}#]/g, " ");
}

const HAN = /[\p{Script=Han}　-〿！-～]/u;
const problems = [];

for (const [key, value] of strings(en)) {
  const m = visibleText(value).match(HAN);
  if (m) problems.push(`en.json ${key}: Chinese in the English site ("${value.slice(0, 60)}")`);
}

for (const [key, value] of strings(zh)) {
  let text = visibleText(value);
  for (const phrase of allow.phrases) text = text.split(phrase).join(" ");
  const latin = text.match(/[A-Za-z][A-Za-z0-9.+'-]*[A-Za-z0-9]|[A-Za-z]/g) ?? [];
  const unknown = [...new Set(latin.map((w) => w.replace(/[.'-]+$/, "")))].filter((w) => !words.has(w));
  if (unknown.length) problems.push(`zh.json ${key}: English in the Chinese site (${unknown.join(", ")})`);
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n✗ ${problems.length} locale purity problem(s). Translate the value, or add a proper noun to scripts/locale-allowlist.json.`);
  process.exit(1);
}
console.log("✓ locale purity: en.json has no Chinese; zh.json English limited to the allowlist");
