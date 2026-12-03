"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Link } from "@/i18n/navigation";
import { type CommentPage, mediaApi, type MediaComment } from "@/lib/media";

export function VideoComments({ id, signedIn, onPosted }: { id: string; signedIn: boolean; onPosted?: () => void }) {
  const t = useTranslations("media");
  const locale = useLocale();
  const [body, setBody] = useState("");
  const key = useRef(crypto.randomUUID()); // one key per draft: retries of the same post dedupe server-side
  const client = useQueryClient();
  const comments = useInfiniteQuery({
    queryKey: ["media-comments", id], initialPageParam: "",
    queryFn: ({ pageParam }) => mediaApi<CommentPage>(`/videos/${id}/comments${pageParam ? `?cursor=${encodeURIComponent(pageParam)}` : ""}`),
    getNextPageParam: (page) => page.next_cursor || undefined, retry: 1,
  });
  const post = useMutation({
    mutationFn: () => mediaApi<MediaComment>(`/videos/${id}/comments`, { method: "POST", json: { body }, headers: { "Idempotency-Key": key.current } }),
    onSuccess: async () => {
      setBody("");
      key.current = crypto.randomUUID();
      onPosted?.();
      await client.invalidateQueries({ queryKey: ["media-comments", id] });
    },
  });
  const items = [...new Map((comments.data?.pages.flatMap((p) => p.comments) ?? []).map((c) => [c.id, c])).values()];
  const when = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const ago = (ms: number) => {
    const minutes = Math.round((ms - Date.now()) / 60_000);
    if (Math.abs(minutes) < 60) return when.format(minutes, "minute");
    const hours = Math.round(minutes / 60);
    return Math.abs(hours) < 24 ? when.format(hours, "hour") : when.format(Math.round(hours / 24), "day");
  };
  return (
    <div className="sv-comments">
      {comments.isPending ? <p role="status" className="sv-muted">{t("loading")}</p> : null}
      {comments.isError ? <div role="alert"><p>{t("commentsError")}</p><button className="c-btn c-btn--secondary c-btn--sm" onClick={() => void comments.refetch()}>{t("retry")}</button></div> : null}
      {!comments.isPending && !comments.isError && !items.length ? <p className="sv-muted">{t("noComments")}</p> : null}
      <ul>
        {items.map((c) => (
          <li key={c.id}>
            <span className="sv-avatar sv-avatar--sm">{c.author.avatar ? <img src={c.author.avatar} alt="" /> : (c.author.display_name || c.author.username).slice(0, 1)}</span>
            <div><p className="sv-comments__name">{c.author.display_name || c.author.username} <time>{ago(c.created_at_ms)}</time></p><p>{c.body}</p></div>
          </li>
        ))}
      </ul>
      {comments.hasNextPage ? (
        <button type="button" className="media-text-button" disabled={comments.isFetchingNextPage} onClick={() => void comments.fetchNextPage()}>
          {comments.isFetchingNextPage ? t("loading") : t("moreComments")}
        </button>
      ) : null}
      {signedIn ? (
        <form className="sv-comments__form" onSubmit={(e) => { e.preventDefault(); post.mutate(); }}>
          <label className="u-visually-hidden" htmlFor={`comment-${id}`}>{t("addComment")}</label>
          <input id={`comment-${id}`} className="c-input" value={body} maxLength={1200} required placeholder={t("addComment")} disabled={post.isPending}
            onChange={(e) => { setBody(e.target.value); key.current = crypto.randomUUID(); }} />
          <button className="c-btn c-btn--primary c-btn--sm" disabled={post.isPending || !body.trim()}>{post.isPending ? t("posting") : t("post")}</button>
          {post.isError ? <p role="alert">{t("actionError")}</p> : null}
        </form>
      ) : <Link className="text-link" href="/login?next=/media">{t("signInToJoin")}</Link>}
    </div>
  );
}
