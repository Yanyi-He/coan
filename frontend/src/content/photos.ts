import registry from "./photos.json";

/**
 * Site photography. Every image the editorial pages use is listed in photos.json with its
 * credit, licence, focal point and a three-stop tone used as the loading background.
 * Placeholder landscapes come from Wikimedia Commons (CC BY / CC BY-SA) and Unsplash
 * (Unsplash License), downloaded by scripts/fetch-photos.mjs; replace them with COAN's own
 * activity photos by editing photos.json.
 */
export interface PhotoEntry {
  id: string;
  src: string;
  commons: string | null;
  /** Direct image URL for photos not on Commons (Unsplash). */
  download?: string | null;
  author: string;
  /** Empty for an image used under its own terms (see `usage`). */
  license: string;
  licenseUrl: string;
  /** "cover": a book cover shown to identify the book; the credits page says so in each language. */
  usage?: "cover";
  source: string;
  position: string;
  tone: [string, string, string];
  caption: { en: string; zh: string };
}

type RawEntry = Omit<PhotoEntry, "id" | "src" | "tone"> & { src?: string; tone: string[] };

const entries = Object.entries(registry as Record<string, unknown>).filter(([k]) => !k.startsWith("$")) as [
  string,
  RawEntry,
][];

export const PHOTOS: Record<string, PhotoEntry> = Object.fromEntries(
  entries.map(([id, raw]) => [
    id,
    {
      ...raw,
      id,
      src: raw.src ?? `/images/ontario/${id}.jpg`,
      tone: [raw.tone[0] ?? "#2a3a40", raw.tone[1] ?? "#2a3a40", raw.tone[2] ?? "#2a3a40"],
    },
  ]),
);

export type PhotoId = keyof typeof PHOTOS & string;

export function photo(id: string): PhotoEntry {
  const p = PHOTOS[id];
  if (!p) throw new Error(`Unknown photo "${id}" — add it to src/content/photos.json`);
  return p;
}

/**
 * The hero rotates through these, in order, starting with Toronto at dusk. Chosen so the
 * left-centre, where the slogan sits, stays calm at both 1440px and 390px.
 */
export const HERO_SLIDES = ["toronto-dusk", "jasper-spirit-island", "michigan-skybridge", "yoho-river", "algonquin-sunset"];

/** Where a photo came from, as shown on /credits. */
export function sourceName(p: PhotoEntry): string {
  if (p.commons) return "Wikimedia Commons";
  if (p.source.includes("unsplash.com")) return "Unsplash";
  if (p.source.includes("pexels.com")) return "Pexels";
  try {
    return new URL(p.source).hostname.replace(/^www\./, ""); // e.g. the publisher's site
  } catch {
    return p.source;
  }
}

/** CSS background that stands in for the photo while it loads (or if it is missing). */
export function toneBackground(p: PhotoEntry): string {
  return `linear-gradient(180deg, ${p.tone[0]} 0%, ${p.tone[1]} 55%, ${p.tone[2]} 100%)`;
}
