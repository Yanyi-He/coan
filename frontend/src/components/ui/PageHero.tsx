import type { ReactNode } from "react";

import { PageHead } from "./PageHead";

/**
 * Coloured page opening for editorial pages (About, Volunteer, Credits): a very large title,
 * a short intro at the lower left and optional link columns on the right, over a faint
 * line drawing of the mark (after Hempel's programme pages).
 */
export function PageHero({
  title,
  intro,
  children,
}: {
  title: string;
  intro?: string;
  tone?: "red" | "ink" | "lake";
  children?: ReactNode;
}) {
  return (
    <PageHead title={title} lead={intro} actions={children ? <div className="page-head__links">{children}</div> : undefined} />
  );
}
