import createMiddleware from "next-intl/middleware";
import { type NextRequest, NextResponse } from "next/server";

import { routing } from "./i18n/routing";
import { SESSION_COOKIE } from "./lib/constants";
import { DEVICE_COOKIE, deviceCookieOptions, FEED_PAGE, isDeviceId } from "./lib/device";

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
  if (PROTECTED.some((re) => re.test(pathname)) && !request.cookies.has(SESSION_COOKIE)) {
    const locale = pathname.split("/")[1] || routing.defaultLocale;
    const url = new URL(`/${locale}/login`, request.url);
    url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }
  const response = intl(request);
  // Issue the anonymous device id before the feed page renders: the page fetches its first
  // feed page on the server, and Next passes cookies set here to that same render.
  if (FEED_PAGE.test(pathname) && !isDeviceId(request.cookies.get(DEVICE_COOKIE)?.value)) {
    response.cookies.set(DEVICE_COOKIE, crypto.randomUUID(), deviceCookieOptions());
  }
  return response;
}

export const config = {
  matcher: ["/((?!api|_next|_vercel|media|brand|.*\\..*).*)"],
};
