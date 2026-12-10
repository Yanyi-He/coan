"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";

import { Avatar } from "@/components/ui/Avatar";
import { LoadState } from "@/components/ui/LoadState";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { notificationPagePath } from "@/lib/notifications";
import type { Notification, Paginated } from "@/lib/types";

function hrefFor(n: Notification): string {
  const data = n.data as Record<string, string | number | undefined>;
  switch (n.target_type) {
    case "comment": case "post": return `/forum/p/${data.post_id ?? n.target_id}#comments`;
    case "conversation": return `/messages/${n.target_id}`;
    case "event": return `/events/${n.target_id}`;
    case "match": case "match_request": return "/mentorship/matches";
    case "redemption": case "donation": return "/account/orders";
    // Staff notice: the application opens in the Django admin, where the résumé is downloaded
    case "volunteer_application":
    case "contact_message":
    // Members get the same target for their own request; it opens the Language page instead
    case "speaking_request": return typeof data.admin_url === "string" && /^https?:\/\//.test(data.admin_url) ? data.admin_url : "/language";
    case "job_source":
    case "weekly_read": return typeof data.admin_url === "string" && /^https?:\/\//.test(data.admin_url) ? data.admin_url : "/account";
    default: return "/account";
  }
}
export function NotificationList() {
  const t = useTranslations("notifications");
  const tc = useTranslations("common");
  const locale = useLocale();
  const client = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ["notifications", locale],
    initialPageParam: "/notifications",
    queryFn: ({ pageParam }) => api<Paginated<Notification>>(pageParam),
    getNextPageParam: (last) => notificationPagePath(last.next),
  });
  const mark = useMutation({
    mutationFn: () => api("/notifications/read", { method: "POST", json: {} }),
    onSuccess: async () => {
      await Promise.all([client.invalidateQueries({ queryKey: ["notifications"] }), client.invalidateQueries({ queryKey: ["unread"] })]);
    },
  });
  const items = [...new Map((list.data?.pages.flatMap((page) => page.results) ?? []).map((n) => [n.id, n])).values()];
  if (list.isPending) return <div role="status" aria-busy="true"><p>{t("loading")}</p><div className="loading-list"><div className="c-skeleton" /><div className="c-skeleton" /><div className="c-skeleton" /></div></div>;
  if (list.isError && !items.length) return <LoadState title={t("loadError")} error><button type="button" className="c-btn" disabled={list.isFetching} aria-busy={list.isFetching} onClick={() => void list.refetch()}>{list.isFetching ? tc("retrying") : tc("retry")}</button></LoadState>;
  return <>
    <div className="toolbar">
      <span className="t-meta">{t("count", { n: items.filter((n) => !n.read_at).length })}</span>
      <button type="button" className="c-btn c-btn--secondary c-btn--sm" disabled={mark.isPending || !items.some((n) => !n.read_at)} onClick={() => mark.mutate()}>{mark.isPending ? t("marking") : t("markAll")}</button>
    </div>
    {mark.isError ? <p className="c-notice c-notice--error" role="alert">{t("markError")}</p> : null}
    {!items.length ? <LoadState title={t("empty")} /> : null}
    <ul className="ledger">{items.map((n) => {
      // Titles arrive in the reader's language; one that has no translation yet is empty
      const title = (typeof n.data.title === "string" ? n.data.title : "") || (n.data.post_title as string | undefined) || (n.data.name as string | undefined) || "";
      const verb = !title && t.has(`verbsUntitled.${n.verb}`) ? `verbsUntitled.${n.verb}` : `verbs.${n.verb}`;
      const href = hrefFor(n);
      const body = <><Avatar name={n.actor?.display_name || n.actor?.username || "COAN"} src={n.actor?.avatar} size="sm" /><span>{t(verb, { actor: n.actor?.display_name || n.actor?.username || "COAN", title })}</span></>;
      const linkStyle = { textDecoration: "none", flexWrap: "nowrap" } as const;
      return <li key={n.id} style={{ alignItems: "center", fontWeight: n.read_at ? 400 : 600 }}>
        {href.startsWith("http") ? <a href={href} className="l-cluster" style={linkStyle}>{body}</a> : <Link href={href} className="l-cluster" style={linkStyle}>{body}</Link>}
        <span className="t-meta">{relativeTime(n.created_at, locale)}</span>
      </li>;
    })}</ul>
    {list.isFetchNextPageError ? <p className="c-notice c-notice--error" role="alert">{t("loadMoreError")}</p> : list.isError && items.length ? <LoadState title={t("loadError")} error><button type="button" className="c-btn" disabled={list.isFetching} onClick={() => void list.refetch()}>{list.isFetching ? tc("retrying") : tc("retry")}</button></LoadState> : null}
    {list.hasNextPage ? <div style={{ marginTop: 24 }}><button className="c-btn c-btn--secondary" type="button" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>{list.isFetchingNextPage ? tc("loading") : list.isFetchNextPageError ? tc("retry") : t("loadMore")}</button></div> : null}
  </>;
}
