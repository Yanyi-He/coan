import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PersonCard } from "@/components/mentorship/PersonCard";
import { PageHead } from "@/components/ui/PageHead";
import { LoadState } from "@/components/ui/LoadState";
import { RetryButton } from "@/components/ui/RetryButton";
import { Link } from "@/i18n/navigation";
import { LANGUAGES, TOPICS } from "@/lib/mentorship";
import { cleanFilters, loadDirectory, parseRole } from "@/server/mentorship";
import { getSession } from "@/server/session";
import { alternates } from "@/lib/alternates";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "mentorship.people" });
  return { title: t("title"), description: t("pageLead"), alternates: alternates(locale, "/mentorship/people") };
}

type Search = { role?: string; topic?: string; language?: string; q?: string; page?: string };

/** The full public directory, one role at a time, with filters and paging. */
export default async function PeoplePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Search>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tp, session, sp] = await Promise.all([
    getTranslations("mentorship"),
    getTranslations("mentorship.people"),
    getSession(),
    searchParams,
  ]);
  const role = parseRole(sp.role);
  const tc = await getTranslations("common");
  const filters = cleanFilters(role, sp);
  const page = Math.max(1, Number(sp.page) || 1);
  const dir = await loadDirectory(locale, filters, page);
  const filtered = Boolean(filters.topic || filters.language || filters.q);

  const href = (over: Partial<Search>) => {
    const q = new URLSearchParams();
    const merged: Search = { role, topic: filters.topic, language: filters.language, q: filters.q, ...over };
    for (const [k, v] of Object.entries(merged)) if (v) q.set(k, String(v));
    return `/mentorship/people?${q}`;
  };

  return (
    <>
      <PageHead
        title={tp("title")}
        lead={tp("pageLead")}
        crumbs={<Link href="/mentorship">{t("title")}</Link>}
        actions={
          <Link className="c-btn" href={`/mentorship/apply?role=${role}`}>
            {role === "mentor" ? t("roles.mentor.cta") : t("roles.mentee.cta")}
          </Link>
        }
      />
      <div className="daylight mentor-field">
        <div className="l-container dir dir--page">
          <nav className="c-tabs dir-tabs" aria-label={tp("tabsLabel")}>
            <Link href="/mentorship/people?role=mentor" aria-current={role === "mentor" ? "page" : undefined}>
              {tp("tabMentors")} {!dir.unavailable || dir.demo ? <span className="dir-tabs__n">{dir.counts.mentor}</span> : null}
            </Link>
            <Link href="/mentorship/people?role=mentee" aria-current={role === "mentee" ? "page" : undefined}>
              {tp("tabMentees")} {!dir.unavailable || dir.demo ? <span className="dir-tabs__n">{dir.counts.mentee}</span> : null}
            </Link>
          </nav>

          <form className="dir-filters" role="search" aria-label={tp("filtersLabel")}>
            <input type="hidden" name="role" value={role} />
            <div>
              <label className="c-label" htmlFor="d-topic">{role === "mentor" ? tp("offers") : tp("needs")}</label>
              <select id="d-topic" name="topic" className="c-select" defaultValue={filters.topic ?? ""}>
                <option value="">{t("allTopics")}</option>
                {TOPICS.map((x) => <option key={x} value={x}>{t(`topics.${x}`)}</option>)}
              </select>
            </div>
            <div>
              <label className="c-label" htmlFor="d-lang">{t("filterLanguage")}</label>
              <select id="d-lang" name="language" className="c-select" defaultValue={filters.language ?? ""}>
                <option value="">{t("allLanguages")}</option>
                {LANGUAGES.map((l) => <option key={l} value={l}>{t(`languages.${l}`)}</option>)}
              </select>
            </div>
            <div className="dir-filters__q">
              <label className="c-label" htmlFor="d-q">{tp("search")}</label>
              <input id="d-q" name="q" type="search" className="c-input" defaultValue={filters.q} placeholder={tp("searchHint")} />
            </div>
            <div className="dir-filters__actions">
              <button className="c-btn" type="submit">{t("apply")}</button>
              {filtered ? <Link className="c-link" href={`/mentorship/people?role=${role}`}>{tp("clear")}</Link> : null}
            </div>
          </form>

          {dir.unavailable ? <LoadState title={tp("loadError")} body={dir.demo ? tp("sampleOffline") : tp("loadErrorBody")} error>
            <RetryButton label={tc("retry")} pendingLabel={tc("retrying")} />
          </LoadState> : null}
          {dir.demo || dir.results.some((p) => p.demo) ? <p className="demo-note" role="note">{tp("demoNote")}</p> : null}
          {!dir.unavailable || dir.demo ? <p className="dir-count" role="status">
            {role === "mentor" ? tp("countMentors", { n: dir.count }) : tp("countMentees", { n: dir.count })}
          </p> : null}

          {dir.results.length ? (
            <div className="person-grid">
              {dir.results.map((p) => (
                <PersonCard key={p.id} person={p} canRequest={Boolean(session)} />
              ))}
            </div>
          ) : !dir.unavailable ? (
            <div className="dir-empty">
              <p className="t-h4">{filtered ? tp("emptyFiltered") : role === "mentor" ? tp("emptyMentors") : tp("emptyMentees")}</p>
              {filtered ? <Link className="c-btn c-btn--secondary" href={`/mentorship/people?role=${role}`}>{tp("clear")}</Link>
                : <Link className="c-btn" href={`/mentorship/apply?role=${role}`}>{role === "mentor" ? t("roles.mentor.cta") : t("roles.mentee.cta")}</Link>}
            </div>
          ) : null}

          {dir.pages > 1 ? (
            <nav className="dir-pager" aria-label={tp("pagerLabel")}>
              {dir.page > 1 ? <Link className="c-cta" href={href({ page: String(dir.page - 1) })} rel="prev">{tp("prev")}</Link> : <span />}
              <span>{tp("pageOf", { page: dir.page, pages: dir.pages })}</span>
              {dir.page < dir.pages ? <Link className="c-cta" href={href({ page: String(dir.page + 1) })} rel="next">{tp("next")}</Link> : <span />}
            </nav>
          ) : null}

          <p className="dir-privacy">
            {tp("privacyNote")} <Link className="c-link" href="/mentorship#privacy">{tp("privacyMore")}</Link>
          </p>
        </div>
      </div>
    </>
  );
}
