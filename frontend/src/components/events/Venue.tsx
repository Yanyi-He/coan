import type { ReactNode } from "react";

/**
 * "Venue, place". The venue and street address are names the organiser wrote and stay as written
 * (translate="no"); the city arrives in the reader's language.
 */
export function Venue({ name, place }: { name?: string; place?: string }): ReactNode {
  const parts = [name ? <span key="n" translate="no">{name}</span> : null, place ? <span key="p">{place}</span> : null].filter(Boolean);
  if (!parts.length) return null;
  return parts.length === 2 ? <>{parts[0]}, {parts[1]}</> : parts[0];
}
