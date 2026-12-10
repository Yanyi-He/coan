import createMiddleware from "next-intl/middleware";
import { type NextRequest, NextResponse } from "next/server";

import { LOCALE_COOKIE, isLocale, routing } from "./i18n/routing";
import { SESSION_COOKIE } from "./lib/constants";

const intl = createMiddleware(routing);

/** Pages that need a member session. The page itself re-validates the session server-side. */
const PROTECTED = [
  /^\/(zh|en)\/account(\/|$)/,
  /^\/(zh|en)\/messages(\/|$)/,
  /^\/(zh|en)\/notifications(\/|$)/,
  /^\/(zh|en)\/forum\/submit$/,
  /^\/(zh|en)\/events\/new$/,
  /^\/(zh|en)\/mentorship\/(apply|matches)$/,
  /^\/(zh|en)\/shop\/donate$/,
];

export default function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  // No language in the path (/, /forum…): the language the visitor chose before, otherwise English
  if (!isLocale(pathname.split("/")[1])) {
    const chosen = request.cookies.get(LOCALE_COOKIE)?.value;
    const locale = isLocale(chosen) ? chosen : routing.defaultLocale;
    const url = new URL(`/${locale}${pathname === "/" ? "" : pathname}${search}`, request.url);
    return NextResponse.redirect(url);
  }
  if (PROTECTED.some((re) => re.test(pathname)) && !request.cookies.has(SESSION_COOKIE)) {
    const locale = pathname.split("/")[1] || routing.defaultLocale;
    const url = new URL(`/${locale}/login`, request.url);
    url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }
  return intl(request);
}

export const config = {
  matcher: ["/((?!api|_next|_vercel|media|brand|.*\\..*).*)"],
};
