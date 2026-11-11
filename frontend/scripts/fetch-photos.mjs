#!/usr/bin/env node
/**
 * Downloads the landscape photos listed in src/content/photos.json into
 * public/images/ontario/<id>.jpg (2560px wide): from Wikimedia Commons when an entry has
 * "commons" (a file name), or straight from "download" (a direct image URL, used for
 * Unsplash photos).
 *
 *   npm run photos            fetch anything missing
 *   npm run photos -- --force re-download everything
 *
 * Runs automatically before `dev` and `build`; it never fails the build: if the network
 * is unavailable it prints a warning and the pages fall back to each photo's tone colour.
 * Entries with neither (or with "src") are your own photos and are skipped.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const root = new URL("..", import.meta.url).pathname;
const outDir = join(root, "public", "images", "ontario");
const force = process.argv.includes("--force");
const quiet = process.argv.includes("--quiet");
const WIDTH = 2560;
// Wikimedia asks automated clients to identify themselves.
const UA = "COAN-website/1.0 (https://coan.ca; photo setup script)";

const registry = JSON.parse(readFileSync(join(root, "src", "content", "photos.json"), "utf8"));
const wanted = Object.entries(registry).filter(
  ([id, p]) =>
    !id.startsWith("$") && (p.commons || p.download) && !p.src && (force || !existsSync(join(outDir, `${id}.jpg`))),
);

if (!wanted.length) {
  if (!quiet) console.log("photos: all present");
  process.exit(0);
}

mkdirSync(outDir, { recursive: true });

async function thumbUrl(file) {
  const api = new URL("https://commons.wikimedia.org/w/api.php");
  api.search = new URLSearchParams({
    action: "query",
    format: "json",
    prop: "imageinfo",
    iiprop: "url",
    iiurlwidth: String(WIDTH),
    titles: `File:${file}`,
  }).toString();
  const res = await fetch(api, { headers: { "User-Agent": UA } });
  if (!res.ok) throw new Error(`Commons API ${res.status}`);
  const page = Object.values((await res.json()).query.pages)[0];
  const info = page?.imageinfo?.[0];
  if (!info) throw new Error(`not found on Commons: ${file}`);
  return info.thumburl || info.url;
}

let ok = 0;
for (const [id, p] of wanted) {
  try {
    const url = p.download || (await thumbUrl(p.commons));
    const res = await fetch(url, { headers: { "User-Agent": UA } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const bytes = Buffer.from(await res.arrayBuffer());
    writeFileSync(join(outDir, `${id}.jpg`), bytes);
    ok += 1;
    console.log(`photos: ${id}.jpg  ${(bytes.length / 1024 / 1024).toFixed(1)} MB  (${p.author}, ${p.license})`);
  } catch (err) {
    console.warn(`photos: could not fetch ${id} (${err instanceof Error ? err.message : err}); the page will show its tone colour`);
  }
}
if (ok) console.log(`photos: ${ok}/${wanted.length} saved to public/images/ontario/`);
