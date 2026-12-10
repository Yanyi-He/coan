import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { cache } from "react";

import { BookmarkButton } from "@/components/forum/BookmarkButton";
import { CommentSection } from "@/components/forum/CommentSection";
import { ReportButton } from "@/components/forum/ReportButton";
import { VoteControl } from "@/components/forum/VoteControl";
import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { ApiError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import type { CommentNode, PostDetail } from "@/lib/types";
import { backend } from "@/server/backend";
import { getSession } from "@/server/session";
import { Breadcrumb } from "@/components/ui/Breadcrumb";

type Loaded =
  | { post: PostDetail }
  | { post: null; original: "en" | "zh" | null };

/** A post the reader's language has no version of yet comes back as `original` (the language it is in). */
const loadPost = cache(async (id: string): Promise<Loaded> => {
  try {
    return { post: await backend<PostDetail>(`/forum/posts/${Number(id)}`) };
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 404) throw err;
    const langs = (err.extra.languages as string[] | undefined) ?? [];
    const original = err.code === "not_in_language" ? (langs.find((l) => l === "en" || l === "zh") as "en" | "zh" | undefined) : undefined;
    return { post: null, original: original ?? null };
  }
});

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const loaded = await loadPost((await params).id);
  if (loaded.post) return { title: loaded.post.title, description: loaded.post.excerpt };
  if (!loaded.original) return {};
  const t = await getTranslations("forum.notInLanguage");
  return { title: t("title"), robots: { index: false } };
}

export default async function PostPage({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const [t, loaded, session] = await Promise.all([getTranslations("forum"), loadPost(id), getSession()]);
  if (!loaded.post) {
    if (!loaded.original) notFound();
    return (
      <div className="l-container l-section--tight">
        <div className="c-empty">
          <h1 className="t-h3">{t("notInLanguage.title")}</h1>
          <p className="t-meta">{t("notInLanguage.body")}</p>
          <div className="c-empty__actions">
            <Link className="c-btn c-btn--secondary" href="/forum">{t("notInLanguage.back")}</Link>
            <Link className="c-link" href={`/forum/p/${Number(id)}`} locale={loaded.original}>
              {t("notInLanguage.original")}
            </Link>
          </div>
        </div>
      </div>
    );
  }
  const post = loaded.post;
  const comments = await backend<{ results: CommentNode[] }>(`/forum/posts/${post.id}/comments`);
  const viewerId = session?.user.id ?? null;

  return (
    <div className="l-container l-section--tight with-aside">
      <article>
        <Breadcrumb>
          <Link href="/forum">{t("title")}</Link>
          <span aria-hidden="true">/</span>
          <Link href={`/forum/c/${post.community.slug}`}>{post.community.name}</Link>
        </Breadcrumb>
        <div className="post-row__meta">
          <Link href={`/u/${post.author.username}`} className="community">
            <Avatar name={post.author.display_name || post.author.username} src={post.author.avatar} size="sm" />
            {post.author.display_name || post.author.username}
          </Link>
          <time dateTime={post.created_at}>{formatDate(post.created_at, locale, { hour: "numeric", minute: "2-digit" })}</time>
          {post.edited_at ? <span>{t("edited")}</span> : null}
          {post.kind === "question" ? (
            <span className={post.is_solved ? "c-badge c-badge--community" : "c-badge c-badge--outline"}>
              {post.is_solved ? t("solved") : t("question")}
            </span>
          ) : null}
        </div>
        <h1 className="post-detail__title">{post.title}</h1>
        {post.url ? (
          <p style={{ marginTop: 12 }}>
            <a className="c-link" href={post.url} target="_blank" rel="noopener noreferrer nofollow">{new URL(post.url).hostname}</a>
          </p>
        ) : null}
        <div className="post-detail__body prose">
          <Markdown text={post.body} />
        </div>
        {post.machine_translated ? <p className="machine-note">{t("machineTranslated")}</p> : null}
        <div className="post-detail__bar">
          <VoteControl target="posts" id={post.id} score={post.score} myVote={post.my_vote} row />
          {viewerId ? <BookmarkButton postId={post.id} saved={post.is_saved} /> : null}
          {viewerId && viewerId !== post.author.id ? <ReportButton target={{ post: post.id }} /> : null}
        </div>
        <CommentSection
          postId={post.id}
          initial={comments.results}
          viewerId={viewerId}
          isAuthor={viewerId === post.author.id}
          acceptedId={post.accepted_comment_id}
          locked={post.is_locked}
        />
      </article>
      <aside className="aside-sticky">
        <div className="c-card c-card--pad">
          <h2 className="t-h4">{post.community.name}</h2>
          <p className="t-meta" style={{ marginTop: 8 }}>{t("aboutCommunity")}</p>
          <Link className="c-btn c-btn--secondary c-btn--block" style={{ marginTop: 16 }} href={`/forum/submit?community=${post.community.slug}`}>
            {t("newPost")}
          </Link>
        </div>
        <div className="c-card c-card--pad">
          <h2 className="t-h4">{t("askAssistant.title")}</h2>
          <p className="t-meta" style={{ marginTop: 8 }}>{t("askAssistant.body")}</p>
          <Link className="c-link" style={{ display: "inline-block", marginTop: 12 }} href={`/assistant/settlement?q=${encodeURIComponent(post.title)}`}>
            {t("askAssistant.cta")}
          </Link>
        </div>
      </aside>
    </div>
  );
}
