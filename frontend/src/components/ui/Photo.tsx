import Image from "next/image";
import type { ReactNode } from "react";

import { photo, toneBackground } from "@/content/photos";

/**
 * A registered photograph (src/content/photos.json) filling its box. The box shows the
 * photo's tone gradient until the image loads, so layouts hold even before
 * `npm run photos` has fetched the files.
 */
export function Photo({
  id,
  sizes,
  className,
  alt = "",
  priority = false,
}: {
  id: string;
  sizes: string;
  className?: string;
  alt?: string;
  priority?: boolean;
}) {
  const p = photo(id);
  return (
    <div
      className={className ? `c-photo ${className}` : "c-photo"}
      style={{ background: toneBackground(p), ["--tone" as string]: toneBackground(p) }}
    >
      <Image src={p.src} alt={alt} fill sizes={sizes} priority={priority} style={{ objectPosition: p.position }} />
    </div>
  );
}

/** "Caption. Photo: Author, CC BY-SA 4.0" — the short credit shown under or over an image. */
export function photoCredit(id: string, locale: string, label: string): { caption: string; credit: ReactNode } {
  const p = photo(id);
  return {
    caption: locale === "zh" ? p.caption.zh : p.caption.en,
    // The photographer's name and the licence are proper nouns: kept as written in both languages
    credit: <>{label} <span translate="no">{p.author}, {p.license}</span></>,
  };
}
