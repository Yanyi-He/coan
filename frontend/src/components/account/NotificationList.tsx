"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import type { Notification, Paginated } from "@/lib/types";

function hrefFor(n: Notification): string {
  const data = n.data as Record<string, string | number | undefined>;
  switch (n.target_type) {
    case "comment":
    case "post":
      return `/forum/p/${data.post_id ?? n.target_id}#comments`;
    case "conversation":
      return `/messages/${n.target_id}`;
    case "event":
      return `/events/${n.target_id}`;
    case "match":
    case "match_request":
      return "/mentorship/matches";
    case "redemption":
    case "donation":
      return "/account/orders";
    default:
      return "/account";
  }
}

export function NotificationList() {
  const t = useTranslations("notifications");
  const locale = useLocale();
  const client = useQueryClient();
  const list = useQuery({ queryKey: ["notifications"], queryFn: () => api<Paginated<Notification>>("/notifications") });

  async function markAll() {
    await api("/notifications/read", { method: "POST", json: {} });
    await Promise.all([list.refetch(), client.invalidateQueries({ queryKey: ["unread"] })]);
  }

  const items = list.data?.results ?? [];
  return (
    <>
      <div className="toolbar">
        <span className="t-meta">{t("count", { n: items.filter((n) => !n.read_at).length })}</span>
        <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={markAll}>{t("markAll")}</button>
      </div>
      {items.length === 0 && !list.isPending ? <div className="c-empty"><p>{t("empty")}</p></div> : null}
      <ul className="ledger">
        {items.map((n) => {
          const title = typeof n.data.title === "object" && n.data.title
            ? (n.data.title as Record<string, string>)[locale] || Object.values(n.data.title as Record<string, string>)[0] || ""
            : (n.data.post_title as string | undefined) ?? "";
          return (
            <li key={n.id} style={{ alignItems: "center", fontWeight: n.read_at ? 400 : 600 }}>
              <Link href={hrefFor(n)} className="l-cluster" style={{ textDecoration: "none", flexWrap: "nowrap" }}>
                <Avatar name={n.actor?.display_name || n.actor?.username || "COAN"} src={n.actor?.avatar} size="sm" />
                <span>{t(`verbs.${n.verb}`, { actor: n.actor?.display_name || n.actor?.username || "COAN", title })}</span>
              </Link>
              <span className="t-meta">{relativeTime(n.created_at, locale)}</span>
            </li>
          );
        })}
      </ul>
    </>
  );
}
