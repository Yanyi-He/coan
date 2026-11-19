#!/usr/bin/env node
/**
 * Builds the cartoon avatar library members can choose from (registration, settings and the
 * mentorship application). Run with `npm run avatars`; the output is committed, so the site
 * itself has no runtime dependency on DiceBear.
 *
 *   public/avatars/<id>.svg       one file per avatar
 *   src/content/avatars.json      ids, style and licence (shown on /credits)
 *
 * People: Open Peeps by Pablo Stanley (CC0 1.0), rendered with DiceBear. Options are pinned,
 * not random, so every face is friendly and the set covers a range of ages, skin tones,
 * hair and head coverings.
 * Animals: drawn for COAN in scripts/animal-avatars.mjs to match the peeps.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { createAvatar } from "@dicebear/core";
import { openPeeps } from "@dicebear/collection";

import { renderAnimals } from "./animal-avatars.mjs";

const root = new URL("..", import.meta.url).pathname;
const outDir = join(root, "public", "avatars");
mkdirSync(outDir, { recursive: true });

// Soft tints from the site palette: blush, ice, frost, sand, sage, peach
const BG = ["f6d8d1", "cfe2e7", "e6ecee", "f3e3c3", "d9e7d3", "f1d3c4"];

const PEEPS = [
  { head: "bun", skinColor: "ffdbb4", face: "smile", clothingColor: "e78276" },
  { head: "short2", skinColor: "edb98a", face: "calm", clothingColor: "8fa7df", accessories: "glasses" },
  { head: "hijab", skinColor: "d08b5b", face: "lovingGrin1", clothingColor: "9ddadb" },
  { head: "afro", skinColor: "694d3d", face: "cute", clothingColor: "ffcf77" },
  { head: "grayShort", skinColor: "ffdbb4", face: "smile", clothingColor: "78e185", accessories: "glasses2" },
  { head: "longCurly", skinColor: "ae5d29", face: "lovingGrin1", clothingColor: "e279c7" },
  { head: "mediumStraight", skinColor: "edb98a", face: "calm", clothingColor: "fdea6b" },
  { head: "short1", skinColor: "d08b5b", face: "smileBig", clothingColor: "8fa7df", facialHair: "full" },
  { head: "bangs", skinColor: "ffdbb4", face: "cheeky", clothingColor: "9ddadb" },
  { head: "dreads1", skinColor: "694d3d", face: "smile", clothingColor: "e78276" },
  { head: "grayBun", skinColor: "edb98a", face: "calm", clothingColor: "e279c7", accessories: "glasses3" },
  { head: "pomp", skinColor: "ffdbb4", face: "smile", clothingColor: "78e185" },
  { head: "long", skinColor: "d08b5b", face: "cute", clothingColor: "ffcf77" },
  { head: "noHair2", skinColor: "ae5d29", face: "smile", clothingColor: "8fa7df", facialHair: "goatee1" },
  { head: "buns", skinColor: "edb98a", face: "cute", clothingColor: "fdea6b" },
  { head: "turban", skinColor: "d08b5b", face: "calm", clothingColor: "9ddadb", facialHair: "full2" },
  { head: "grayMedium", skinColor: "edb98a", face: "smile", clothingColor: "e78276", accessories: "glasses4" },
  { head: "short3", skinColor: "694d3d", face: "lovingGrin2", clothingColor: "78e185" },
  { head: "mediumBangs", skinColor: "ffdbb4", face: "calm", clothingColor: "e279c7" },
  { head: "cornrows", skinColor: "ae5d29", face: "smile", clothingColor: "fdea6b" },
  { head: "twists", skinColor: "694d3d", face: "cute", clothingColor: "8fa7df" },
  { head: "short4", skinColor: "ffdbb4", face: "calm", clothingColor: "9ddadb", facialHair: "full3" },
  { head: "bun2", skinColor: "d08b5b", face: "smile", clothingColor: "ffcf77", accessories: "glasses5" },
  { head: "flatTop", skinColor: "edb98a", face: "lovingGrin1", clothingColor: "e78276" },
];

const manifest = [];

PEEPS.forEach((opts, i) => {
  const id = `peep-${String(i + 1).padStart(2, "0")}`;
  const svg = createAvatar(openPeeps, {
    seed: id,
    backgroundColor: [BG[i % BG.length]],
    head: [opts.head],
    skinColor: [opts.skinColor],
    face: [opts.face],
    clothingColor: [opts.clothingColor],
    accessories: opts.accessories ? [opts.accessories] : [],
    accessoriesProbability: opts.accessories ? 100 : 0,
    facialHair: opts.facialHair ? [opts.facialHair] : [],
    facialHairProbability: opts.facialHair ? 100 : 0,
    maskProbability: 0,
  }).toString();
  writeFileSync(join(outDir, `${id}.svg`), svg);
  manifest.push({ id, group: "people", style: "Open Peeps", creator: "Pablo Stanley", license: "CC0 1.0" });
});

for (const [id, svg] of renderAnimals()) {
  writeFileSync(join(outDir, `${id}.svg`), svg);
  manifest.push({ id, group: "animals", style: "COAN animals", creator: "COAN", license: "" });
}

writeFileSync(join(root, "src", "content", "avatars.json"), `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`avatars: ${manifest.length} written to public/avatars/`);
