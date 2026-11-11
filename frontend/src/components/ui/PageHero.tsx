import type { ReactNode } from "react";

import { LogoOutline } from "@/components/brand/Logo";

/**
 * Coloured page opening for editorial pages (About, Volunteer, Credits): a very large title,
 * a short intro at the lower left and optional link columns on the right, over a faint
 * line drawing of the mark (after Hempel's programme pages).
 */
export function PageHero({
  title,
  intro,
  tone = "red",
  children,
}: {
  title: string;
  intro?: string;
  tone?: "red" | "ink" | "lake";
  children?: ReactNode;
}) {
  return (
    <section className={`page-hero page-hero--${tone}`} data-tone="dark">
      <LogoOutline className="page-hero__mark" />
      <div className="g-wrap g-12 page-hero__grid">
        <h1 className="page-hero__title">{title}</h1>
        {intro ? <p className="page-hero__intro">{intro}</p> : null}
        {children ? <div className="page-hero__aside">{children}</div> : null}
      </div>
    </section>
  );
}
