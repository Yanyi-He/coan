"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { type MediaComment, mediaPagePath } from "@/lib/media";
import type { Paginated } from "@/lib/types";

export function VideoComments({ id, signedIn }: { id: string; signedIn: boolean }) {
  const t = useTranslations("media");
  const [body, setBody] = useState("");
  const key = useRef(crypto.randomUUID());
  const client = useQueryClient();
  const comments = useInfiniteQuery({ queryKey: ["media-comments", id], initialPageParam: `/media/videos/${id}/comments`,
    queryFn: ({ pageParam }) => api<Paginated<MediaComment>>(pageParam),
    getNextPageParam: (page) => mediaPagePath(page.next, `videos/${id}/comments`), retry: 1,
  });
  const post = useMutation({ mutationFn: () => api(`/media/videos/${id}/comments`, { method: "POST", json: { body }, headers: { "Idempotency-Key": key.current } }),
    onSuccess: async () => { setBody(""); key.current = crypto.randomUUID(); await client.invalidateQueries({ queryKey: ["media-comments", id] }); await client.invalidateQueries({ queryKey: ["media-feed"] }); },
  });
  const items = [...new Map((comments.data?.pages.flatMap((p) => p.results) ?? []).map((c) => [c.id, c])).values()];
  return <section className="media-comments" aria-label={t("comments")}>
    <h3>{t("comments")}</h3>
    {comments.isPending ? <p role="status">{t("loading")}</p> : null}
    {comments.isError ? <div role="alert"><p>{t("commentsError")}</p><button className="c-btn c-btn--secondary c-btn--sm" onClick={() => void comments.refetch()}>{t("retry")}</button></div> : null}
    {!comments.isPending && !comments.isError && !items.length ? <p>{t("noComments")}</p> : null}
    <ul>{items.map((c) => <li key={c.id}><Avatar name={c.author.display_name || c.author.username} src={c.author.avatar} size="sm" /><div><strong>{c.author.display_name || c.author.username}</strong><p>{c.body}</p></div></li>)}</ul>
    {comments.hasNextPage ? <button type="button" className="c-btn c-btn--secondary c-btn--sm" disabled={comments.isFetchingNextPage} onClick={() => void comments.fetchNextPage()}>{comments.isFetchingNextPage ? t("loading") : t("moreComments")}</button> : null}
    {signedIn ? <form onSubmit={(e) => { e.preventDefault(); post.mutate(); }}>
      <label htmlFor={`comment-${id}`}>{t("addComment")}</label><textarea id={`comment-${id}`} className="c-textarea" value={body} maxLength={1200} required rows={3} disabled={post.isPending} onChange={(e) => { setBody(e.target.value); key.current = crypto.randomUUID(); }} />
      {post.isError ? <p role="alert">{t("actionError")}</p> : null}
      <button className="c-btn c-btn--action" disabled={post.isPending || !body.trim()}>{post.isPending ? t("posting") : t("post")}</button>
    </form> : <Link className="text-link" href="/login?next=/media">{t("signInToJoin")}</Link>}
  </section>;
}
