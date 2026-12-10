// Builds the assistant persona art in public/images/coan/assistant/ from the
// source drawings in assets/assistant/. Run with `npm run art:assistant` after
// replacing a source file; the outputs are committed.
//
// Poses are exported at 2x the largest display size (160px tall). The avatar is
// a square head crop of the laptop pose; the round frame and backdrop are CSS.
import { mkdir } from "node:fs/promises";

import sharp from "sharp";

const SRC = new URL("../assets/assistant/", import.meta.url);
const OUT = new URL("../public/images/coan/assistant/", import.meta.url);

const POSES = ["laptop", "wave", "think", "run", "serve"];
const POSE_HEIGHT = 320;
const AVATAR_SIZES = [96, 192];
// Head crop of beaver-laptop.webp in source pixels (1448 x 1086).
const AVATAR_CROP = { left: 362, top: 24, width: 660, height: 660 };

const webp = { quality: 86, alphaQuality: 90, effort: 6 };

await mkdir(OUT, { recursive: true });

for (const pose of POSES) {
  const input = new URL(`beaver-${pose}.webp`, SRC).pathname;
  const output = new URL(`${pose}.webp`, OUT).pathname;
  const info = await sharp(input).trim({ threshold: 10 }).resize({ height: POSE_HEIGHT }).webp(webp).toFile(output);
  console.log(`${pose}.webp ${info.width}x${info.height} ${info.size} B`);
}

for (const size of AVATAR_SIZES) {
  const input = new URL("beaver-laptop.webp", SRC).pathname;
  const output = new URL(`avatar-${size}.webp`, OUT).pathname;
  const info = await sharp(input).extract(AVATAR_CROP).resize(size, size).webp(webp).toFile(output);
  console.log(`avatar-${size}.webp ${info.width}x${info.height} ${info.size} B`);
}
