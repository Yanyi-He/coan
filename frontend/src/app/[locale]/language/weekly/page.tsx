import type { Metadata } from "next";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";

import { weekNoon } from "@/components/language/WeeklyReadFeature";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { RetryButton } from "@/components/ui/RetryButton";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import type { WeeklyCard } from "@/lib/language";
import type { Paginated } from "@/lib/types";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "language.archive" });
  return { title: t("title"), alternates: alternates(locale, "/language/weekly") };
}

export default async function WeeklyArchivePage({ params, searchParams }: {
  params: Promise<{ locale: string }>; searchParams: Promise<{ page?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { page: raw } = await searchParams;
  const page = Math.max(1, Number.parseInt(raw ?? "1", 10) || 1);
  const [t, tw, tr, tc, current] = await Promise.all([
    getTranslations("language.archive"), getTranslations("language.weekly"), getTranslations("language.reader"),
    getTranslations("common"), getLocale(),
  ]);
  const data = await backend<Paginated<WeeklyCard>>(`/language/weekly/archive?page=${page}`, { auth: false, revalidate: 600 }).catch(() => null);
  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/language">{tr("back")}</Link>} />
      <div className="daylight">
        <div className="l-container jobs-page">
          {!data ? (
            <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState>
          ) : !data.results.length ? (
            <LoadState title={t("empty")} />
          ) : (
            <>
              <ol className="archive-list">
                {data.results.map((r) => (
                  <li key={`${r.week}-${r.mode}`}>
                    <Link href={`/language/weekly/${r.week}${r.mode === "guided" ? "?mode=guided" : ""}`}>
                      <span className="archive-list__week">{tw("weekOf", { date: formatDate(weekNoon(r.week), current) })}</span>
                      <strong lang="en">{r.title}</strong>
                      <span className="archive-list__meta">
                        {[r.source, r.meta.cefr ? tw("level", { cefr: r.meta.cefr }) : "", r.meta.read_minutes ? tw("minutes", { n: r.meta.read_minutes }) : "", r.mode === "guided" ? tw("guided") : ""].filter(Boolean).join(" · ")}
                      </span>
                    </Link>
                  </li>
                ))}
              </ol>
              <nav className="jobs-pager" aria-label={t("title")}>
                {data.previous ? <Link className="c-btn c-btn--secondary" href={`/language/weekly?page=${page - 1}`} rel="prev">{t("prev")}</Link> : <span />}
                {data.next ? <Link className="c-btn c-btn--secondary" href={`/language/weekly?page=${page + 1}`} rel="next">{t("next")}</Link> : null}
              </nav>
            </>
          )}
        </div>
      </div>
    </>
  );
}
