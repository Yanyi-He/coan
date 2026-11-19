/**
 * Animal avatars, drawn for COAN to sit beside the Open Peeps faces: the same pastel
 * backgrounds, black ink outlines and a little shirt in the peeps' clothing colours, so the
 * two sets read as one family. Each animal is a front-facing head on shoulders in a
 * 200 x 200 box; generate-avatars.mjs writes them to public/avatars/animal-<name>.svg.
 */

const INK = "#1b1b1b";
const SW = 3.2;
const line = (w = SW) => `stroke="${INK}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"`;
const CHEEK = "#ff8f8f";

const eye = (x, y, r = 4.6) =>
  `<circle cx="${x}" cy="${y}" r="${r}" fill="${INK}"/><circle cx="${x + r * 0.35}" cy="${y - r * 0.38}" r="${r * 0.32}" fill="#fff"/>`;
const eyes = (y, dx = 16, r) => eye(100 - dx, y, r) + eye(100 + dx, y, r);
const cheeks = (y, dx = 26, o = 0.42) =>
  `<ellipse cx="${100 - dx}" cy="${y}" rx="7" ry="4.2" fill="${CHEEK}" opacity="${o}"/><ellipse cx="${100 + dx}" cy="${y}" rx="7" ry="4.2" fill="${CHEEK}" opacity="${o}"/>`;
/** A small "ω" smile hanging from a point under the nose. */
const smile = (y, w = 9, drop = 3.5) =>
  `<path d="M100 ${y} v${drop} M100 ${y + drop} q-${w / 2} ${w * 0.55} -${w} ${w * 0.1} M100 ${y + drop} q${w / 2} ${w * 0.55} ${w} ${w * 0.1}" ${line(2.6)}/>`;
/** Mirror a path's x coordinates about the centre line (absolute commands only). */
const mirror = (d) =>
  d.replace(/(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)/g, (_, x, y) => `${200 - Number(x)} ${y}`);
const pair = (d, attrs) => `<path d="${d}" ${attrs}/><path d="${mirror(d)}" ${attrs}/>`;

/** Shoulders in a shirt, rising from the bottom edge; the head is drawn over the top. */
const shirt = (color) =>
  `<path d="M38 206 C40 170 64 146 100 146 C136 146 160 170 162 206 Z" fill="#${color}" ${line()}/>` +
  `<path d="M84 152 Q100 166 116 152" ${line(2.6)}/>`;

const ANIMALS = [
  {
    id: "cat",
    bg: "f3e3c3",
    shirt: "8fa7df",
    draw: () => {
      const fur = "#f2a65e";
      return (
        pair("M58 86 L60 44 Q62 38 68 41 L96 62 Z", `fill="${fur}" ${line()}`) +
        pair("M65 76 L66 51 L84 64 Z", `fill="#f7c4b8"`) +
        `<ellipse cx="100" cy="104" rx="48" ry="42" fill="${fur}" ${line()}/>` +
        `<path d="M100 64 v11 M88 66 l2.5 9 M112 66 l-2.5 9" stroke="#d27a34" stroke-width="4" stroke-linecap="round"/>` +
        eyes(101) +
        cheeks(114, 27) +
        `<path d="M95 110 h10 l-5 5.5 z" fill="#ee8a8a" ${line(2.2)}/>` +
        smile(115.5) +
        pair("M70 110 L53 110 M70 116 L54 120", line(2.2))
      );
    },
  },
  {
    id: "dog",
    bg: "cfe2e7",
    shirt: "ffcf77",
    draw: () => {
      const fur = "#f3dcb4";
      return (
        `<circle cx="100" cy="102" r="44" fill="${fur}" ${line()}/>` +
        `<ellipse cx="118" cy="93" rx="11" ry="9" fill="#e4c08c"/>` +
        pair("M66 66 C48 68 40 98 48 124 C52 136 66 134 68 122 C70 104 72 86 78 72 Z", `fill="#a8714a" ${line()}`) +
        `<ellipse cx="100" cy="121" rx="22" ry="16" fill="#fff6ea"/>` +
        eyes(99) +
        cheeks(116, 27) +
        `<ellipse cx="100" cy="113" rx="7.5" ry="5.2" fill="${INK}"/>` +
        `<path d="M96 126 q4 10 8 0" fill="#f28b8b" ${line(2.2)}/>` +
        smile(118, 10, 4)
      );
    },
  },
  {
    id: "rabbit",
    bg: "f6d8d1",
    shirt: "9ddadb",
    draw: () => {
      const fur = "#f8f4ee";
      return (
        `<ellipse cx="80" cy="50" rx="12.5" ry="31" transform="rotate(-9 80 50)" fill="${fur}" ${line()}/>` +
        `<ellipse cx="80" cy="52" rx="6" ry="21" transform="rotate(-9 80 52)" fill="#f6c1c8"/>` +
        `<ellipse cx="120" cy="50" rx="12.5" ry="31" transform="rotate(9 120 50)" fill="${fur}" ${line()}/>` +
        `<ellipse cx="120" cy="52" rx="6" ry="21" transform="rotate(9 120 52)" fill="#f6c1c8"/>` +
        `<circle cx="100" cy="106" r="42" fill="${fur}" ${line()}/>` +
        eyes(103, 15) +
        cheeks(116, 25, 0.5) +
        `<path d="M96 113 h8 l-4 4.5 z" fill="#f29aa5" ${line(2)}/>` +
        `<rect x="95.5" y="121" width="9" height="8" rx="2" fill="#fff" ${line(2)}/>` +
        `<path d="M100 121 v8" ${line(1.6)}/>` +
        smile(117.5, 8, 2.5)
      );
    },
  },
  {
    id: "bear",
    bg: "d9e7d3",
    shirt: "e78276",
    draw: () => {
      const fur = "#b6835a";
      return (
        `<circle cx="65" cy="67" r="14" fill="${fur}" ${line()}/><circle cx="135" cy="67" r="14" fill="${fur}" ${line()}/>` +
        `<circle cx="65" cy="67" r="7" fill="#e9c9a3"/><circle cx="135" cy="67" r="7" fill="#e9c9a3"/>` +
        `<circle cx="100" cy="104" r="44" fill="${fur}" ${line()}/>` +
        `<ellipse cx="100" cy="120" rx="20" ry="15" fill="#ecd0ad" ${line(2.4)}/>` +
        eyes(99, 17) +
        cheeks(113, 29, 0.38) +
        `<ellipse cx="100" cy="113" rx="6.5" ry="4.6" fill="${INK}"/>` +
        smile(117, 9, 3.5)
      );
    },
  },
  {
    id: "panda",
    bg: "d9e7d3",
    shirt: "fdea6b",
    draw: () => {
      const black = "#26282b";
      return (
        `<circle cx="63" cy="67" r="15" fill="${black}" ${line()}/><circle cx="137" cy="67" r="15" fill="${black}" ${line()}/>` +
        `<circle cx="100" cy="104" r="45" fill="#fbfbf8" ${line()}/>` +
        `<ellipse cx="82" cy="102" rx="11" ry="14" transform="rotate(28 82 102)" fill="${black}"/>` +
        `<ellipse cx="118" cy="102" rx="11" ry="14" transform="rotate(-28 118 102)" fill="${black}"/>` +
        `<circle cx="84" cy="100" r="4.2" fill="#fff"/><circle cx="85" cy="100.5" r="2.4" fill="${INK}"/>` +
        `<circle cx="116" cy="100" r="4.2" fill="#fff"/><circle cx="115" cy="100.5" r="2.4" fill="${INK}"/>` +
        cheeks(119, 29, 0.45) +
        `<ellipse cx="100" cy="116" rx="6" ry="4.2" fill="${INK}"/>` +
        smile(119.5, 9, 3)
      );
    },
  },
  {
    id: "fox",
    bg: "e6ecee",
    shirt: "78e185",
    draw: () => {
      const fur = "#ee8b4a";
      return (
        pair("M56 94 L58 42 Q60 35 67 39 L98 64 Z", `fill="${fur}" ${line()}`) +
        pair("M64 80 L65 50 L85 65 Z", `fill="#4a3a33"`) +
        `<ellipse cx="100" cy="104" rx="48" ry="42" fill="${fur}"/>` +
        `<path d="M54 106 C62 124 82 132 100 146 C118 132 138 124 146 106 C130 112 114 112 100 122 C86 112 70 112 54 106 Z" fill="#fff6ec"/>` +
        `<ellipse cx="100" cy="104" rx="48" ry="42" ${line()}/>` +
        eyes(100, 18) +
        `<ellipse cx="100" cy="124" rx="6" ry="4.4" fill="${INK}"/>` +
        smile(128, 8, 2.5)
      );
    },
  },
  {
    id: "elephant",
    bg: "f6d8d1",
    shirt: "8fa7df",
    draw: () => {
      const skin = "#a9bdcc";
      return (
        `<ellipse cx="54" cy="98" rx="30" ry="36" fill="${skin}" ${line()}/><ellipse cx="146" cy="98" rx="30" ry="36" fill="${skin}" ${line()}/>` +
        `<ellipse cx="56" cy="100" rx="18" ry="24" fill="#f2c1cc"/><ellipse cx="144" cy="100" rx="18" ry="24" fill="#f2c1cc"/>` +
        `<circle cx="100" cy="98" r="42" fill="${skin}" ${line()}/>` +
        eyes(94, 17) +
        cheeks(109, 28, 0.42) +
        `<path d="M90 106 C90 126 92 142 106 148 C114 151 122 146 121 138 C114 141 109 136 109 126 L110 106" fill="${skin}" ${line()}/>` +
        `<path d="M93 122 h14 M95 132 h12" ${line(2)}/>`
      );
    },
  },
  {
    id: "hippo",
    bg: "f3e3c3",
    shirt: "9ddadb",
    draw: () => {
      const skin = "#b3a3d4";
      return (
        `<ellipse cx="70" cy="64" rx="9" ry="11" fill="${skin}" ${line()}/><ellipse cx="130" cy="64" rx="9" ry="11" fill="${skin}" ${line()}/>` +
        `<ellipse cx="70" cy="65" rx="4.5" ry="6" fill="#ecb9cb"/><ellipse cx="130" cy="65" rx="4.5" ry="6" fill="#ecb9cb"/>` +
        `<ellipse cx="100" cy="94" rx="40" ry="34" fill="${skin}" ${line()}/>` +
        `<ellipse cx="100" cy="123" rx="48" ry="27" fill="#d6c9ec" ${line()}/>` +
        eyes(88, 16) +
        `<ellipse cx="86" cy="114" rx="4" ry="5.5" fill="#6c5a8f"/><ellipse cx="114" cy="114" rx="4" ry="5.5" fill="#6c5a8f"/>` +
        cheeks(126, 33, 0.45) +
        `<path d="M80 132 q20 11 40 0" ${line(2.6)}/>`
      );
    },
  },
  {
    id: "dinosaur",
    bg: "e6ecee",
    shirt: "e279c7",
    draw: () => {
      const skin = "#8ccf78";
      return (
        `<path d="M76 70 L84 47 L97 64 Z M93 62 L103 38 L114 62 Z M110 64 L121 47 L127 72 Z" fill="#ffcf5c" ${line()}/>` +
        `<rect x="55" y="58" width="90" height="90" rx="42" fill="${skin}" ${line()}/>` +
        `<ellipse cx="100" cy="124" rx="31" ry="18" fill="#c3e6b1"/>` +
        `<circle cx="100" cy="75" r="4" fill="#6fb85d"/><circle cx="88" cy="72" r="2.6" fill="#6fb85d"/><circle cx="112" cy="72" r="2.6" fill="#6fb85d"/>` +
        eyes(97, 18, 5) +
        cheeks(115, 31, 0.45) +
        `<ellipse cx="93" cy="115" rx="2" ry="2.6" fill="${INK}"/><ellipse cx="107" cy="115" rx="2" ry="2.6" fill="${INK}"/>` +
        `<path d="M81 127 q19 14 38 0" ${line(2.6)}/>` +
        `<path d="M106 132.5 l3 5 l3 -5.4" fill="#fff" ${line(1.8)}/>`
      );
    },
  },
  {
    id: "lion",
    bg: "cfe2e7",
    shirt: "e78276",
    draw: () => {
      const mane = "#e49a37";
      const bumps = Array.from({ length: 14 }, (_, i) => {
        const a = (i / 14) * Math.PI * 2;
        return `<circle cx="${(100 + Math.cos(a) * 50).toFixed(1)}" cy="${(100 + Math.sin(a) * 50).toFixed(1)}" r="15" fill="${mane}" ${line()}/>`;
      }).join("");
      return (
        bumps +
        `<circle cx="100" cy="100" r="50" fill="${mane}"/>` +
        `<circle cx="73" cy="70" r="9" fill="#f7cf7a" ${line()}/><circle cx="127" cy="70" r="9" fill="#f7cf7a" ${line()}/>` +
        `<circle cx="73" cy="70" r="4.5" fill="${mane}"/><circle cx="127" cy="70" r="4.5" fill="${mane}"/>` +
        `<circle cx="100" cy="103" r="37" fill="#f7cf7a" ${line()}/>` +
        `<ellipse cx="93" cy="120" rx="10" ry="8" fill="#fdebc2"/><ellipse cx="107" cy="120" rx="10" ry="8" fill="#fdebc2"/>` +
        eyes(99, 14) +
        cheeks(113, 24, 0.4) +
        `<path d="M94 111 h12 q0 6 -6 8 q-6 -2 -6 -8 z" fill="#8a5a3c" ${line(2)}/>` +
        smile(119, 8, 2.5)
      );
    },
  },
  {
    id: "koala",
    bg: "f1d3c4",
    shirt: "78e185",
    draw: () => {
      const fur = "#a3abb5";
      return (
        `<circle cx="60" cy="76" r="22" fill="${fur}" ${line()}/><circle cx="140" cy="76" r="22" fill="${fur}" ${line()}/>` +
        `<circle cx="62" cy="78" r="13" fill="#e6e9ec"/><circle cx="138" cy="78" r="13" fill="#e6e9ec"/>` +
        `<circle cx="100" cy="106" r="42" fill="${fur}" ${line()}/>` +
        eyes(100, 19) +
        cheeks(118, 28, 0.45) +
        `<ellipse cx="100" cy="114" rx="10" ry="14" fill="#3d4148"/>` +
        `<ellipse cx="97" cy="108" rx="3" ry="4" fill="#fff" opacity="0.35"/>` +
        `<path d="M93 131.5 q7 5 14 0" ${line(2.6)}/>`
      );
    },
  },
  {
    id: "raccoon",
    bg: "f3e3c3",
    shirt: "e279c7",
    draw: () => {
      const fur = "#a7abb2";
      return (
        pair("M60 86 L62 50 Q64 44 70 47 L94 66 Z", `fill="${fur}" ${line()}`) +
        pair("M67 76 L68 55 L84 66 Z", `fill="#eef0f2"`) +
        `<ellipse cx="100" cy="105" rx="48" ry="42" fill="${fur}" ${line()}/>` +
        `<path d="M100 66 v16" stroke="#7f858d" stroke-width="7" stroke-linecap="round"/>` +
        `<path d="M66 92 Q82 84 94 94 M134 92 Q118 84 106 94" stroke="#f4f5f6" stroke-width="5" stroke-linecap="round"/>` +
        `<path d="M55 102 C63 90 84 92 100 102 C116 92 137 90 145 102 C139 113 120 115 100 108 C80 115 61 113 55 102 Z" fill="#33363b"/>` +
        `<ellipse cx="100" cy="125" rx="19" ry="13" fill="#eef0f2"/>` +
        `<circle cx="82" cy="102" r="4.4" fill="#fff"/><circle cx="83" cy="102.5" r="2.5" fill="${INK}"/>` +
        `<circle cx="118" cy="102" r="4.4" fill="#fff"/><circle cx="117" cy="102.5" r="2.5" fill="${INK}"/>` +
        `<ellipse cx="100" cy="118" rx="6" ry="4.4" fill="${INK}"/>` +
        smile(121.5, 8, 3)
      );
    },
  },
  {
    id: "beaver",
    bg: "cfe2e7",
    shirt: "ffcf77",
    draw: () => {
      const fur = "#a86f45";
      return (
        `<circle cx="66" cy="70" r="10" fill="${fur}" ${line()}/><circle cx="134" cy="70" r="10" fill="${fur}" ${line()}/>` +
        `<circle cx="66" cy="70" r="5" fill="#7d5032"/><circle cx="134" cy="70" r="5" fill="#7d5032"/>` +
        `<circle cx="100" cy="104" r="44" fill="${fur}" ${line()}/>` +
        `<ellipse cx="91" cy="119" rx="12" ry="10" fill="#e5c39d"/><ellipse cx="109" cy="119" rx="12" ry="10" fill="#e5c39d"/>` +
        eyes(98, 18) +
        cheeks(112, 30, 0.4) +
        `<ellipse cx="100" cy="111" rx="8" ry="5.5" fill="#3b2a20"/>` +
        `<path d="M86 124 q14 4 28 0" ${line(2.4)}/>` +
        `<rect x="93" y="124.5" width="14" height="13" rx="2.5" fill="#fff" ${line(2.2)}/>` +
        `<path d="M100 125 v12" ${line(1.8)}/>`
      );
    },
  },
  {
    id: "moose",
    bg: "d9e7d3",
    shirt: "8fa7df",
    draw: () => {
      const fur = "#8b5d3f";
      return (
        pair("M68 66 C50 64 34 52 30 34 C38 38 43 33 45 26 C50 34 55 33 58 26 C62 36 68 38 71 32 C76 44 76 56 74 66 Z", `fill="#dcb889" ${line()}`) +
        pair("M66 86 C52 84 42 76 40 68 C50 66 62 70 72 78 Z", `fill="${fur}" ${line()}`) +
        `<rect x="62" y="58" width="76" height="92" rx="36" fill="${fur}" ${line()}/>` +
        `<ellipse cx="100" cy="128" rx="30" ry="20" fill="#6f4932"/>` +
        eyes(94, 16) +
        cheeks(110, 27, 0.4) +
        `<ellipse cx="90" cy="125" rx="3.5" ry="5" fill="#2e1d14"/><ellipse cx="110" cy="125" rx="3.5" ry="5" fill="#2e1d14"/>` +
        `<path d="M90 138 q10 6 20 0" ${line(2.6)}/>`
      );
    },
  },
  {
    id: "penguin",
    bg: "cfe2e7",
    shirt: "e78276",
    draw: () =>
      `<circle cx="100" cy="102" r="46" fill="#2d3239" ${line()}/>` +
      `<path d="M100 78 C88 66 64 70 62 94 C60 118 80 138 100 142 C120 138 140 118 138 94 C136 70 112 66 100 78 Z" fill="#fbfbf9"/>` +
      eyes(100, 16) +
      cheeks(114, 26, 0.5) +
      `<path d="M90 111 Q100 107 110 111 Q104 121 100 123 Q96 121 90 111 Z" fill="#f6a43a" ${line(2.2)}/>`,
  },
  {
    id: "frog",
    bg: "f6d8d1",
    shirt: "fdea6b",
    draw: () => {
      const skin = "#8fd07d";
      // Outline first at twice the width, then the fills on top: one clean silhouette
      const shapes = (attrs) =>
        `<circle cx="76" cy="66" r="17" ${attrs}/><circle cx="124" cy="66" r="17" ${attrs}/><ellipse cx="100" cy="110" rx="50" ry="38" ${attrs}/>`;
      return (
        shapes(`fill="${INK}" stroke="${INK}" stroke-width="${SW * 2}" stroke-linejoin="round"`) +
        shapes(`fill="${skin}"`) +
        `<circle cx="76" cy="64" r="10" fill="#fff" ${line(2.4)}/><circle cx="124" cy="64" r="10" fill="#fff" ${line(2.4)}/>` +
        eye(77, 65, 5) +
        eye(123, 65, 5) +
        `<circle cx="94" cy="100" r="1.9" fill="${INK}"/><circle cx="106" cy="100" r="1.9" fill="${INK}"/>` +
        cheeks(112, 34, 0.5) +
        `<path d="M72 116 q28 22 56 0" ${line(2.6)}/>`
      );
    },
  },
];

export const ANIMAL_IDS = ANIMALS.map((a) => `animal-${a.id}`);

/** Every animal as [id, svg]. */
export function renderAnimals() {
  return ANIMALS.map((a) => [
    `animal-${a.id}`,
    // Drawn on 200 x 200, framed a little closer so a head fills the circle like a peep's does
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="12 12 176 176" fill="none">` +
      `<rect width="200" height="200" fill="#${a.bg}"/>` +
      shirt(a.shirt) +
      a.draw() +
      `</svg>\n`,
  ]);
}
