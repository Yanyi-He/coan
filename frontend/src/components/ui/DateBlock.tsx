import { dateParts } from "@/lib/format";

export function DateBlock({ iso, locale }: { iso: string; locale: string }) {
  const { month, day, weekday } = dateParts(iso, locale);
  return (
    <time className="c-date" dateTime={iso}>
      <span className="c-date__month">{month}</span>
      <span className="c-date__day">{day}</span>
      <span className="c-date__weekday">{weekday}</span>
    </time>
  );
}
