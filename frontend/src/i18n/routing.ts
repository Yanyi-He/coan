import { defineRouting } from "next-intl/routing";

export const locales = ["en", "zh"] as const;
export type Locale = (typeof locales)[number];

/** The visitor's own choice, written only when they click the language switch (one year). */
export const LOCALE_COOKIE = "coan_locale";
export const LOCALE_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;

/**
 * English first for everyone. No detection from the browser's language and no next-intl cookie:
 * the middleware sends unprefixed paths to the language the visitor chose (LOCALE_COOKIE) or to
 * English, and opening a shared /zh/… link does not change that choice. Pages write their own
 * hreflang alternates, so the middleware does not add a Link header.
 */
export const routing = defineRouting({
  locales,
  defaultLocale: "en",
  localePrefix: "always",
  localeDetection: false,
  localeCookie: false,
  alternateLinks: false,
});

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (locales as readonly string[]).includes(value);
}
