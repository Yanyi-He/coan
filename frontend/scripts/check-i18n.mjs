#!/usr/bin/env node
/**
 * Bilingual completeness check (runs in CI):
 *  1. en.json and zh.json have exactly the same keys and value types;
 *  2. every literal key used via useTranslations/getTranslations exists;
 *  3. every dynamic key prefix (t(`arms.${x}`)) exists as an object.
 * Usage: node scripts/check-i18n.mjs [--list]
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = new URL("..", import.meta.url).pathname;
const load = (l) => JSON.parse(readFileSync(join(root, "messages", `${l}.json`), "utf8"));
const catalogs = { en: load("en"), zh: load("zh") };

function flatten(obj, prefix = "", out = new Map()) {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    out.set(key, Array.isArray(v) ? "array" : typeof v);
    if (v && typeof v === "object" && !Array.isArray(v)) flatten(v, key, out);
  }
  return out;
}
const flat = { en: flatten(catalogs.en), zh: flatten(catalogs.zh) };
const problems = [];

for (const [a, b] of [["en", "zh"], ["zh", "en"]]) {
  for (const [key, type] of flat[a]) {
    if (!flat[b].has(key)) problems.push(`missing in ${b}.json: ${key}`);
    else if (flat[b].get(key) !== type) problems.push(`type mismatch for ${key}: ${a}=${type} ${b}=${flat[b].get(key)}`);
  }
}

function* walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* walk(path);
    else if (/\.(tsx?|mts)$/.test(name)) yield path;
  }
}

const DECL = /const\s+(\w+)\s*=\s*(?:await\s+)?(?:useTranslations|getTranslations)\(\s*(?:"([^"]*)"|\{[^}]*namespace:\s*"([^"]*)"[^}]*\})?\s*\)/g;
const MULTI = /const\s*\[([^\]]+)\]\s*=\s*await\s+Promise\.all\(\[([\s\S]*?)\]\)/g;
const used = new Set();

for (const file of walk(join(root, "src"))) {
  const src = readFileSync(file, "utf8");
  // Declarations are resolved positionally: a call uses the closest preceding
  // declaration of that variable, so several components per file work.
  const decls = [];
  for (const m of src.matchAll(DECL)) decls.push({ name: m[1], ns: m[2] ?? m[3] ?? "", at: m.index });
  for (const m of src.matchAll(MULTI)) {
    const names = m[1].split(",").map((s) => s.trim());
    const items = m[2].split(/,(?![^(]*\))/).map((s) => s.trim()).filter(Boolean);
    names.forEach((name, i) => {
      const ns = /getTranslations\(\s*"([^"]*)"\s*\)/.exec(items[i] ?? "")?.[1];
      if (/^\w+$/.test(name) && ns !== undefined) decls.push({ name, ns, at: m.index });
    });
  }
  const names = new Set(decls.map((d) => d.name));
  for (const v of names) {
    const call = new RegExp(`\\b${v}(?:\\.raw|\\.rich|\\.markup)?\\(\\s*(["\`])([^"\`]+)\\1`, "g");
    for (const m of src.matchAll(call)) {
      const decl = decls.filter((d) => d.name === v && d.at <= m.index).sort((a, b) => b.at - a.at)[0];
      if (!decl) continue;
      const key = m[2];
      const full = decl.ns ? `${decl.ns}.${key}` : key;
      const where = relative(root, file);
      if (m[1] === "`" && key.includes("${")) {
        const prefix = full.slice(0, full.indexOf("${")).replace(/\.$/, "");
        used.add(`${prefix}.*`);
        if (flat.en.get(prefix) !== "object") problems.push(`dynamic prefix not an object: ${prefix} (${where})`);
      } else {
        used.add(full);
        if (!flat.en.has(full)) problems.push(`unknown key: ${full} (${where})`);
      }
    }
  }
}

if (process.argv.includes("--list")) console.log([...used].sort().join("\n"));
if (problems.length) {
  console.error([...new Set(problems)].sort().join("\n"));
  console.error(`\n✗ ${new Set(problems).size} i18n problem(s)`);
  process.exit(1);
}
console.log(`✓ ${flat.en.size} keys, en/zh in sync, ${used.size} usages resolved`);
