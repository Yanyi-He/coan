import { getTranslations } from "next-intl/server";
import { LoadState } from "@/components/ui/LoadState";
import { RetryButton } from "@/components/ui/RetryButton";

import { Link } from "@/i18n/navigation";
import type { Community, Paginated, Post } from "@/lib/types";
import { backend } from "@/server/backend";

import { PostRow } from "./PostRow";

const SORTS = ["hot", "new", "top", "active"] as const;
const WINDOWS = ["day", "week", "month", "year", "all"] as const;

export interface FeedParams {
  sort?: string;
  t?: string;
  q?: string;
  page?: string;
}

function qs(base: Record<string, string | undefined>, patch: Record<string, string | undefined>): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...base, ...patch })) if (v) params.set(k, v);
  const s = params.toString();
  return s ? `?${s}` : "";
}

export async function ForumFeed({ community, params }: { community?: string; params: FeedParams }) {
  const t = await getTranslations("forum");
  const tc = await getTranslations("common");
  const sort = SORTS.includes(params.sort as (typeof SORTS)[number]) ? params.sort! : "hot";
  const window = WINDOWS.includes(params.t as (typeof WINDOWS)[number]) ? params.t! : "week";
  const page = Math.max(1, Number(params.page) || 1);
  const query = new URLSearchParams({ sort, t: window, page: String(page) });
  if (community) query.set("community", community);
  if (params.q) query.set("q", params.q);

  const [feed, communities] = await Promise.all([
    backend<Paginated<Post>>(`/forum/posts?${query}`).catch(() => null),
    backend<Community[]>("/forum/communities", { auth: false, revalidate: 300 }).catch(() => [] as Community[]),
  ]);
  const base = { sort, t: sort === "top" ? window : undefined, q: params.q };
  const path = community ? `/forum/c/${community}` : "/forum";

  return (
    <div className="l-container l-section--tight with-aside">
      <div>
        <div className="toolbar">
          <nav className="c-tabs" aria-label={t("sortLabel")}>
            {SORTS.map((s) => (
              <Link key={s} href={`${path}${qs(base, { sort: s, t: s === "top" ? window : undefined, page: undefined })}`}
                aria-current={s === sort ? "page" : undefined}>
                {t(`sort.${s}`)}
              </Link>
            ))}
          </nav>
          <form className="l-cluster" role="search" action="">
            <input type="hidden" name="sort" value={params.q ? "relevance" : sort} />
            <label htmlFor="forum-q" className="u-visually-hidden">{t("search")}</label>
            <input id="forum-q" name="q" className="c-input" defaultValue={params.q} placeholder={t("search")} style={{ width: 240 }} />
          </form>
        </div>
        {sort === "top" ? (
          <div className="l-cluster" style={{ marginBottom: 16 }}>
            {WINDOWS.map((w) => (
              <Link key={w} className={w === window ? "c-btn c-btn--sm" : "c-btn c-btn--sm c-btn--secondary"}
                href={`${path}${qs(base, { t: w, page: undefined })}`}>
                {t(`window.${w}`)}
              </Link>
            ))}
          </div>
        ) : null}

        {feed === null ? (
          <LoadState title={t("loadError")} body={tc("unavailableBody")} error><RetryButton label={tc("retry")} pendingLabel={tc("retrying")} /></LoadState>
        ) : feed.results.length === 0 ? (
          <div className="c-empty">
            <h2 className="t-h4">{t("empty.title")}</h2>
            <p className="t-meta">{t("empty.body")}</p>
            <Link className="c-btn" href={community ? `/forum/submit?community=${community}` : "/forum/submit"}>
              {t("newPost")}
            </Link>
          </div>
        ) : (
          <ol className="post-list">
            {feed.results.map((post) => (
              <PostRow key={post.id} post={post} />
            ))}
          </ol>
        )}

        {feed && (feed.previous || feed.next) ? (
          <nav className="c-pagination" aria-label={t("pagination")}>
            {feed.previous ? (
              <Link className="c-btn c-btn--secondary" href={`${path}${qs(base, { page: String(page - 1) })}`}>{t("prev")}</Link>
            ) : <span />}
            {feed.next ? (
              <Link className="c-btn c-btn--secondary" href={`${path}${qs(base, { page: String(page + 1) })}`}>{t("next")}</Link>
            ) : null}
          </nav>
        ) : null}
      </div>

      <aside className="aside-sticky">
        <Link href={community ? `/forum/submit?community=${community}` : "/forum/submit"} className="c-btn c-btn--primary c-btn--lg c-btn--block">
          {t("newPost")}
        </Link>
        <nav aria-labelledby="communities-h">
          <h2 id="communities-h" className="t-h4" style={{ marginBottom: 8 }}>{t("communities")}</h2>
          <ul className="side-list">
            <li>
              <Link href="/forum" aria-current={!community ? "page" : undefined}>{t("allCommunities")}</Link>
            </li>
            {communities.map((c) => (
              <li key={c.slug}>
                <Link href={`/forum/c/${c.slug}`} aria-current={community === c.slug ? "page" : undefined}>
                  <span className="l-cluster" style={{ ["--cluster" as string]: "10px" }}>
                    <span className="swatch" style={{ background: c.color }} />
                    {c.name}
                  </span>
                  <span className="t-meta">{c.post_count}</span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="c-card c-card--pad">
          <h2 className="t-h4">{t("guidelines.title")}</h2>
          <ul className="prose t-small" style={{ marginTop: 8, paddingLeft: "1.1em" }}>
            {(t.raw("guidelines.items") as string[]).map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}
