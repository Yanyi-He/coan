"use client";

import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";
import { LOCALE_COOKIE, LOCALE_COOKIE_MAX_AGE, type Locale } from "@/i18n/routing";

/** Remember an explicit choice; it decides where / and other unprefixed links go next time. */
function remember(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE}; samesite=lax`;
}

/** Switches language on the same page (path and query kept) and remembers the choice. */
export function LocaleSwitch({ className = "lang-switch" }: { className?: string }) {
  const locale = useLocale();
  const pathname = usePathname(); // already without the locale prefix, dynamic segments resolved
  const search = useSearchParams().toString();
  const t = useTranslations("nav");
  const href = search ? `${pathname}?${search}` : pathname;

  return (
    <div className={className} role="group" aria-label={t("language")}>
      <Link href={href} locale="zh" aria-current={locale === "zh"} lang="zh-CN" hrefLang="zh-CN" onClick={() => remember("zh")}>
        中文
      </Link>
      <Link href={href} locale="en" aria-current={locale === "en"} lang="en" hrefLang="en" onClick={() => remember("en")}>
        EN
      </Link>
    </div>
  );
}
