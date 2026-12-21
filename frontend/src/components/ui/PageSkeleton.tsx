"use client";

import { useTranslations } from "next-intl";

/**
 * The placeholder shown while a list page waits for the backend, used by the `loading.tsx` files.
 *
 * Those files sit beside the pages that need them, never above a page that calls `notFound()`: a
 * loading boundary makes Next send the 200 status and start streaming before the page has run, so a
 * missing post would answer 200 with a "not found" body, which search engines index as a real page.
 * Index pages with such children live in an `(index)` route group for the same reason.
 *
 * A client component: loading boundaries receive no params, and a server component here would make
 * next-intl read the locale from the request headers, which turns static pages into per-request ones.
 */
export function PageSkeleton() {
  const t = useTranslations("common");
  return (
    <div className="l-container l-section page-skeleton" role="status" aria-busy="true">
      <span className="u-visually-hidden">{t("loading")}</span>
      <div className="c-skeleton page-skeleton__title" />
      <div className="c-skeleton page-skeleton__lead" />
      <div className="page-skeleton__rows">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="c-skeleton page-skeleton__row" />
        ))}
      </div>
    </div>
  );
}
