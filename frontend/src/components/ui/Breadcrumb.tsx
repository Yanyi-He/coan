import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

/** The trail above a page title, named in the page's language for screen readers. */
export function Breadcrumb({ children }: { children: ReactNode }) {
  const t = useTranslations("common");
  return <nav className="breadcrumb" aria-label={t("breadcrumb")}>{children}</nav>;
}
