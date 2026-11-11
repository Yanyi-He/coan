import type { ReactNode } from "react";

import { Link } from "@/i18n/navigation";

/** Small outlined call-to-action with a leading arrow: the site's standard secondary link. */
export function Cta({ href, children, tone }: { href: string; children: ReactNode; tone?: "light" }) {
  return (
    <Link href={href} className={tone ? `c-cta c-cta--${tone}` : "c-cta"}>
      <svg viewBox="0 0 12 12" aria-hidden="true">
        <path d="M2 6h7M6 3l3 3-3 3" fill="none" stroke="currentColor" strokeWidth="1.4" />
      </svg>
      {children}
    </Link>
  );
}

/** Round arrow used in front of links on white cards (join band, volunteer roles). */
export function ArrowDot() {
  return (
    <svg className="arrow-dot" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="16" />
      <path d="M10 16h11M17 11.5l4.5 4.5-4.5 4.5" fill="none" strokeWidth="2" />
    </svg>
  );
}
