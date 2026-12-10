import { Photo } from "@/components/ui/Photo";

/**
 * Placeholder artwork used until editors upload photography: a tonal panel with
 * topographic lines and a simple glyph, coloured by category. An uploaded image (`src`) wins;
 * otherwise a registered photo (`photo`, from photos.json) fills the frame.
 */
const PALETTES: Record<string, [string, string]> = {
  essentials: ["#dce7ec", "#1c4155"],
  merch: ["#fbeeee", "#8f1b24"],
  service: ["#e8f2ee", "#2e6150"],
  experience: ["#fbf3e6", "#9a5b12"],
  community_item: ["#edf1f3", "#34444e"],
  story: ["#133447", "#a8dccf"],
  event: ["#1c4155", "#ffffff"],
};

const GLYPHS: Record<string, string> = {
  essentials: "M8 18h48v28H8zM8 26h48M16 38h12",
  merch: "M20 22c0-7 5-12 12-12s12 5 12 12M12 22h40l-4 32H16z",
  service: "M14 10h28l10 10v34H14zM42 10v10h10M22 30h22M22 38h22M22 46h14",
  experience: "M10 20h44v8a4 4 0 000 8v8H10v-8a4 4 0 000-8zM28 20v24",
  community_item: "M32 54s-20-11-20-26a10 10 0 0120-4 10 10 0 0120 4c0 15-20 26-20 26z",
  story: "M12 46l14-16 10 10 8-8 8 14M12 12h40v40H12zM40 22a3 3 0 100 .1",
  event: "M12 16h40v36H12zM12 26h40M22 10v10M42 10v10",
};

export function Art({
  kind,
  src,
  alt = "",
  ratio = "4 / 3",
  photo,
  sizes = "(max-width: 760px) 50vw, 25vw",
}: {
  kind: string;
  src?: string | null;
  alt?: string;
  ratio?: string;
  photo?: string | null;
  sizes?: string;
}) {
  const [bg, fg] = PALETTES[kind] ?? PALETTES.community_item!;
  return (
    <span className="c-art" style={{ ["--ratio" as string]: ratio, ["--art-bg" as string]: bg, ["--art-fg" as string]: fg }}>
      {src ? (
        <img src={src} alt={alt} loading="lazy" />
      ) : photo ? (
        <Photo id={photo} sizes={sizes} className="c-art__photo" alt={alt} />
      ) : (
        <>
          <svg className="c-art__lines" viewBox="0 0 200 150" preserveAspectRatio="none" aria-hidden="true">
            <g fill="none" stroke={fg} strokeWidth="0.8">
              <path d="M-10 120 C40 90 80 140 130 100 S190 70 210 90" />
              <path d="M-10 100 C40 70 80 120 130 80 S190 50 210 70" />
              <path d="M-10 80 C40 50 80 100 130 60 S190 30 210 50" />
              <path d="M-10 60 C40 30 80 80 130 40 S190 10 210 30" />
              <path d="M-10 40 C40 10 80 60 130 20 S190 -10 210 10" />
            </g>
          </svg>
          <svg className="c-art__glyph" viewBox="0 0 64 64" aria-hidden="true">
            <path d={GLYPHS[kind] ?? GLYPHS.community_item} fill="none" stroke={fg} strokeWidth="2.4"
              strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {alt ? <span className="u-visually-hidden">{alt}</span> : null}
        </>
      )}
    </span>
  );
}
