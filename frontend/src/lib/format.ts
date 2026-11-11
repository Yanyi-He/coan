const TZ = "America/Toronto";

export function formatDate(iso: string, locale: string, opts: Intl.DateTimeFormatOptions = {}): string {
  return new Intl.DateTimeFormat(locale === "zh" ? "zh-CN" : "en-CA", {
    timeZone: TZ,
    year: "numeric",
    month: "short",
    day: "numeric",
    ...opts,
  }).format(new Date(iso));
}

export function formatTime(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale === "zh" ? "zh-CN" : "en-CA", {
    timeZone: TZ,
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(iso));
}

/** Parts for the calendar date block used on event cards. */
export function dateParts(iso: string, locale: string): { month: string; day: string; weekday: string } {
  const date = new Date(iso);
  const loc = locale === "zh" ? "zh-CN" : "en-CA";
  return {
    month: new Intl.DateTimeFormat(loc, { timeZone: TZ, month: "short" }).format(date),
    day: new Intl.DateTimeFormat(loc, { timeZone: TZ, day: "numeric" }).format(date).replace("日", ""),
    weekday: new Intl.DateTimeFormat(loc, { timeZone: TZ, weekday: "short" }).format(date),
  };
}

export function relativeTime(iso: string, locale: string, now: number = Date.now()): string {
  const diff = (new Date(iso).getTime() - now) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale === "zh" ? "zh-CN" : "en", { numeric: "auto" });
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["year", 31_536_000],
    ["month", 2_592_000],
    ["week", 604_800],
    ["day", 86_400],
    ["hour", 3_600],
    ["minute", 60],
  ];
  for (const [unit, seconds] of units) {
    if (Math.abs(diff) >= seconds) return rtf.format(Math.round(diff / seconds), unit);
  }
  return rtf.format(Math.round(diff), "second");
}

export function formatNumber(value: number, locale: string): string {
  return new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA").format(value);
}

export function formatPrice(cents: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA", { style: "currency", currency }).format(cents / 100);
}

export function initials(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return "?";
  if (/[一-鿿]/.test(trimmed)) return trimmed.slice(-2);
  return trimmed
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}
