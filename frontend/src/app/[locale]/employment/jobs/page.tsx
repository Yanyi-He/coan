import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { JobCard } from "@/components/jobs/JobCard";
import { LoadState } from "@/components/ui/LoadState";
import { PageHead } from "@/components/ui/PageHead";
import { RetryButton } from "@/components/ui/RetryButton";
import { Link } from "@/i18n/navigation";
import { JOB_CATEGORIES, type JobCard as Job, type Paginated } from "@/lib/types";
import { backend } from "@/server/backend";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "employment.jobs.page" });
  return { title: t("title"), description: t("description"), alternates: alternates(locale, "/employment/jobs") };
}

const FILTER_KEYS = ["category", "country", "province", "city", "remote", "posted_within", "q", "page"] as const;
const REMOTE = ["remote", "hybrid", "onsite"] as const;
const DAYS = [3, 7, 14, 30] as const;

type Search = Partial<Record<(typeof FILTER_KEYS)[number], string>>;

function clean(raw: Search): Record<string, string> {
  const out: Record<string, string> = {};
  for (const key of FILTER_KEYS) {
    const value = (raw[key] ?? "").toString().trim().slice(0, 100);
    if (value) out[key] = value;
  }
  return out;
}

/**
 * Every job, filterable. The filters are a plain GET form, so the page works without JavaScript
 * and every result set has a shareable URL. The API is page-numbered; prev/next keep the filters.
 */
export default async function JobsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Search>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tj, te, tc, raw] = await Promise.all([
    getTranslations("employment.jobs.page"), getTranslations("employment.jobs"), getTranslations("employment"),
    getTranslations("common"), searchParams,
  ]);
  const filters = clean(raw);
  const page = Math.max(1, Number.parseInt(filters.page ?? "1", 10) || 1);
  const query = new URLSearchParams({ ...filters, page: String(page), page_size: "48" });
  const data = await backend<Paginated<Job>>(`/jobs?${query}`, { auth: false, revalidate: 300 }).catch(() => null);
  const link = (p: number) => {
    const next = new URLSearchParams({ ...filters, page: String(p) });
    return `/employment/jobs?${next}`;
  };
  const filtered = Object.keys(filters).some((k) => k !== "page");

  return (
    <>
      <PageHead title={t("title")} crumbs={<Link href="/employment">{te("title")}</Link>} />
      <div className="daylight">
        <div className="l-container jobs-page jobs-layout">
          <form className="jobs-filters glass glass--light" method="get" action={`/${locale}/employment/jobs`} aria-labelledby="filters-h">
            <h2 id="filters-h">{t("filtersTitle")}</h2>
            <div className="c-field">
              <label className="c-label" htmlFor="f-q">{t("q")}</label>
              <input id="f-q" className="c-input" name="q" defaultValue={filters.q} placeholder={t("qPlaceholder")} />
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-category">{t("category")}</label>
              <select id="f-category" className="c-input" name="category" defaultValue={filters.category ?? ""}>
                <option value="">{t("allCategories")}</option>
                {JOB_CATEGORIES.map((c) => <option key={c} value={c}>{tj(`categories.${c}`)}</option>)}
              </select>
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-country">{t("country")}</label>
              <select id="f-country" className="c-input" name="country" defaultValue={filters.country ?? ""}>
                <option value="">{t("canada")}</option>
                <option value="US">{t("us")}</option>
                <option value="ALL">{t("anyCountry")}</option>
              </select>
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-province">{t("province")}</label>
              <input id="f-province" className="c-input" name="province" maxLength={2} defaultValue={filters.province}
                aria-describedby="f-province-help" autoCapitalize="characters" />
              <p className="c-help" id="f-province-help">{t("provinceHint")}</p>
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-city">{t("city")}</label>
              <input id="f-city" className="c-input" name="city" defaultValue={filters.city} />
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-remote">{t("remote")}</label>
              <select id="f-remote" className="c-input" name="remote" defaultValue={filters.remote ?? ""}>
                <option value="">{t("anyRemote")}</option>
                {REMOTE.map((r) => <option key={r} value={r}>{tj(`remote.${r}`)}</option>)}
              </select>
            </div>
            <div className="c-field">
              <label className="c-label" htmlFor="f-posted">{t("posted")}</label>
              <select id="f-posted" className="c-input" name="posted_within" defaultValue={filters.posted_within ?? ""}>
                <option value="">{t("anyTime")}</option>
                {DAYS.map((d) => <option key={d} value={d}>{t("lastDays", { n: d })}</option>)}
              </select>
            </div>
            <div className="jobs-filters__actions">
              <button type="submit" className="c-btn c-btn--primary">{t("apply")}</button>
              {filtered ? <Link className="text-link" href="/employment/jobs">{t("clear")}</Link> : null}
            </div>
          </form>

          <section aria-labelledby="results-h">
            <h2 id="results-h" className="u-visually-hidden">{t("title")}</h2>
            {!data ? (
              <LoadState title={tc("unavailable")} body={tc("unavailableBody")} error>
                <RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />
              </LoadState>
            ) : data.results.length === 0 ? (
              <LoadState title={filtered ? t("noResults") : tj("noneYet")}>
                {filtered ? <Link className="c-btn c-btn--secondary" href="/employment/jobs">{t("clear")}</Link> : null}
              </LoadState>
            ) : (
              <>
                <div className="jobs-results__bar">
                  <p className="t-meta" role="status">{t("count", { n: data.count ?? data.results.length })}</p>
                  <p className="t-meta">{t("sortedNewest")} · {t("pageOf", { page })}</p>
                </div>
                <ul className="job-grid">
                  {data.results.map((job) => (
                    <li key={job.id}><JobCard job={job} tone="light" /></li>
                  ))}
                </ul>
                <nav className="jobs-pager" aria-label={t("pageOf", { page })}>
                  {data.previous ? <Link className="c-btn c-btn--secondary" href={link(page - 1)} rel="prev">{t("prev")}</Link> : <span />}
                  {data.next ? <Link className="c-btn c-btn--secondary" href={link(page + 1)} rel="next">{t("next")}</Link> : null}
                </nav>
              </>
            )}
            <aside className="jobs-sources" aria-labelledby="sources-note-h">
              <h2 id="sources-note-h">{t("sourcesTitle")}</h2>
              <p>{t("sourcesBody")}</p>
            </aside>
          </section>
        </div>
      </div>
    </>
  );
}
