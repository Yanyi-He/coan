"use client";

import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

/** Switches language on the same page (path and query kept); content and UI both follow the locale. */
export function LocaleSwitch({ className = "lang-switch" }: { className?: string }) {
  const locale = useLocale();
  const pathname = usePathname(); // already without the locale prefix, dynamic segments resolved
  const search = useSearchParams().toString();
  const t = useTranslations("nav");
  const href = search ? `${pathname}?${search}` : pathname;

  return (
    <div className={className} role="group" aria-label={t("language")}>
      <Link href={href} locale="zh" aria-current={locale === "zh"} lang="zh-CN" hrefLang="zh-CN">
        中文
      </Link>
      <Link href={href} locale="en" aria-current={locale === "en"} lang="en" hrefLang="en">
        EN
      </Link>
    </div>
  );
}
