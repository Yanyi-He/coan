/** Keep cursor pagination on the same BFF resource, even when DRF returns an absolute URL. */
export function notificationPagePath(next: string | null): string | undefined {
  if (!next) return undefined;
  const url = new URL(next, "https://coan.invalid");
  if (!/^\/api\/v1\/notifications\/?$/.test(url.pathname) && !/^\/notifications\/?$/.test(url.pathname)) {
    throw new Error("Unexpected notification pagination path");
  }
  return `/notifications${url.search}`;
}
