"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { relativeTime } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import type { CommentNode } from "@/lib/types";

import { ReportButton } from "./ReportButton";
import { VoteControl } from "./VoteControl";

interface Props {
  postId: number;
  initial: CommentNode[];
  viewerId: number | null;
  isAuthor: boolean;
  acceptedId: number | null;
  locked: boolean;
}

export function CommentSection({ postId, initial, viewerId, isAuthor, acceptedId, locked }: Props) {
  const t = useTranslations("forum");
  const [tree, setTree] = useState(initial);
  const [accepted, setAccepted] = useState(acceptedId);
  const [sort, setSort] = useState("best");

  async function reload(nextSort = sort) {
    const res = await api<{ results: CommentNode[] }>(`/forum/posts/${postId}/comments?sort=${nextSort}`);
    setTree(res.results);
  }

  async function accept(commentId: number) {
    await api(`/forum/posts/${postId}/accept`, { method: "POST", json: { comment: commentId } });
    setAccepted(commentId);
  }

  const total = countNodes(tree);

  return (
    <section id="comments" aria-labelledby="comments-h" style={{ marginTop: 32 }}>
      <div className="toolbar">
        <h2 id="comments-h" className="t-h4">{t("comments", { n: total })}</h2>
        <label className="l-cluster t-meta">
          {t("sortComments")}
          <select className="c-select" style={{ width: "auto", minHeight: 36 }} value={sort}
            onChange={(e) => { setSort(e.target.value); void reload(e.target.value); }}>
            {["best", "top", "new", "old"].map((s) => (
              <option key={s} value={s}>{t(`commentSort.${s}`)}</option>
            ))}
          </select>
        </label>
      </div>

      {locked ? (
        <p className="c-notice">{t("lockedNotice")}</p>
      ) : viewerId ? (
        <ReplyForm postId={postId} parentId={null} onDone={() => reload()} autoFocus={false} />
      ) : (
        <p className="c-notice">
          <Link className="c-link" href={`/login?next=/forum/p/${postId}`}>{t("loginToComment")}</Link>
        </p>
      )}

      {tree.length === 0 ? <p className="t-meta" style={{ marginTop: 24 }}>{t("noComments")}</p> : null}
      <div>
        {tree.map((node) => (
          <Comment key={node.id} node={node} ctx={{ postId, viewerId, isAuthor, accepted, locked, accept, reload }} />
        ))}
      </div>
    </section>
  );
}

function countNodes(nodes: CommentNode[]): number {
  return nodes.reduce((n, c) => n + (c.status === "published" ? 1 : 0) + countNodes(c.children), 0);
}

interface Ctx {
  postId: number;
  viewerId: number | null;
  isAuthor: boolean;
  accepted: number | null;
  locked: boolean;
  accept: (id: number) => Promise<void>;
  reload: () => Promise<void>;
}

function Comment({ node, ctx }: { node: CommentNode; ctx: Ctx }) {
  const t = useTranslations("forum");
  const locale = useLocale();
  const [collapsed, setCollapsed] = useState(false);
  const [replying, setReplying] = useState(false);
  const visible = node.status === "published" && node.author;
  // Written in the other language and not translated yet: the reply keeps its place in the thread
  const pending = Boolean(node.pending_translation);
  const isAccepted = ctx.accepted === node.id;

  return (
    <div className={isAccepted ? "comment comment--accepted" : "comment"}>
      <div className="comment__rail">
        {visible ? <Avatar name={node.author!.display_name || node.author!.username} src={node.author!.avatar} size="sm" /> : <span className="c-avatar c-avatar--sm" />}
        {node.children.length ? (
          <button type="button" className="thread-line" aria-expanded={!collapsed}
            aria-label={collapsed ? t("expandThread") : t("collapseThread")} onClick={() => setCollapsed((c) => !c)} />
        ) : null}
      </div>
      <div>
        <div className="comment__head">
          {visible ? (
            <Link href={`/u/${node.author!.username}`}><strong>{node.author!.display_name || node.author!.username}</strong></Link>
          ) : (
            <strong>{t(node.status === "removed" ? "removed" : "deleted")}</strong>
          )}
          <time dateTime={node.created_at}>{relativeTime(node.created_at, locale)}</time>
          {node.edited_at ? <span>{t("edited")}</span> : null}
          {isAccepted ? <span className="c-badge c-badge--community">{t("acceptedAnswer")}</span> : null}
        </div>
        {collapsed ? null : (
          <>
            {visible && pending ? <p className="comment__pending t-meta">{t("pendingTranslation")}</p> : null}
            {visible && !pending ? (
              <div className="comment__body prose">
                <Markdown text={node.body} />
                {node.machine_translated ? <p className="machine-note">{t("machineTranslated")}</p> : null}
              </div>
            ) : null}
            {visible && !pending ? (
              <div className="comment__actions">
                <VoteControl target="comments" id={node.id} score={node.score} myVote={node.my_vote} row />
                {ctx.viewerId && !ctx.locked ? (
                  <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => setReplying((r) => !r)}>
                    {t("reply")}
                  </button>
                ) : null}
                {ctx.isAuthor && !isAccepted && node.author!.id !== ctx.viewerId ? (
                  <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => ctx.accept(node.id)}>
                    {t("markSolution")}
                  </button>
                ) : null}
                {ctx.viewerId ? <ReportButton target={{ comment: node.id }} /> : null}
              </div>
            ) : null}
            {replying ? (
              <ReplyForm postId={ctx.postId} parentId={node.id} autoFocus
                onDone={async () => { setReplying(false); await ctx.reload(); }} onCancel={() => setReplying(false)} />
            ) : null}
            {node.children.map((child) => (
              <Comment key={child.id} node={child} ctx={ctx} />
            ))}
          </>
        )}
      </div>
    </div>
  );
}

function ReplyForm({ postId, parentId, onDone, onCancel, autoFocus }: {
  postId: number;
  parentId: number | null;
  onDone: () => Promise<void> | void;
  onCancel?: () => void;
  autoFocus: boolean;
}) {
  const t = useTranslations("forum");
  const te = useTranslations("errors");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = `reply-${parentId ?? "root"}`;

  return (
    <form className="reply-form" onSubmit={async (e) => {
      e.preventDefault();
      if (!body.trim()) return;
      setBusy(true);
      setError(null);
      try {
        await api("/forum/comments", { method: "POST", json: { post: postId, parent: parentId, body } });
        setBody("");
        await onDone();
      } catch (err) {
        setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
      } finally {
        setBusy(false);
      }
    }}>
      <label htmlFor={id} className="u-visually-hidden">{t("replyPlaceholder")}</label>
      <textarea id={id} className="c-textarea" value={body} onChange={(e) => setBody(e.target.value)}
        placeholder={t("replyPlaceholder")} autoFocus={autoFocus} maxLength={10000} />
      {error ? <p className="c-error" role="alert">{error}</p> : null}
      <div className="reply-form__actions">
        {onCancel ? <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={onCancel}>{t("cancel")}</button> : null}
        <button type="submit" className="c-btn c-btn--sm" disabled={busy || !body.trim()}>{busy ? t("posting") : t("postReply")}</button>
      </div>
    </form>
  );
}
