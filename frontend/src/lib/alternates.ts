import type { Metadata } from "next";

/**
 * hreflang links for one page: itself as canonical, the same page in the other language, and
 * English as x-default. Content that exists in one language only passes `only`, so no alternate
 * points at a page that would say "not available in this language".
 */
export function alternates(locale: string, path: string, only?: "en" | "zh"): Metadata["alternates"] {
  const p = path === "/" ? "" : path;
  const languages: Record<string, string> = {};
  if (only !== "zh") languages.en = `/en${p}`;
  if (only !== "en") languages["zh-CN"] = `/zh${p}`;
  if (!only || only === "en") languages["x-default"] = `/en${p}`;
  return { canonical: `/${locale}${p}`, languages };
}
