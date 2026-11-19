import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BookmarkButton } from "@/components/forum/BookmarkButton";
import { CommentSection } from "@/components/forum/CommentSection";
import { ReportButton } from "@/components/forum/ReportButton";
import { TranslateText } from "@/components/forum/TranslateText";
import { VoteControl } from "@/components/forum/VoteControl";
import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import type { CommentNode, PostDetail } from "@/lib/types";
import { backend, backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";

const loadPost = (id: string) => backendOrNull<PostDetail>(`/forum/posts/${Number(id)}`);

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const post = await loadPost((await params).id);
  return post ? { title: post.title, description: post.excerpt } : {};
}

export default async function PostPage({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const [t, post, session] = await Promise.all([getTranslations("forum"), loadPost(id), getSession()]);
  if (!post) notFound();
  const comments = await backend<{ results: CommentNode[] }>(`/forum/posts/${post.id}/comments`);
  const viewerId = session?.user.id ?? null;

  return (
    <div className="l-container l-section--tight with-aside">
      <article>
        <nav className="breadcrumb" aria-label="Breadcrumb">
          <Link href="/forum">{t("title")}</Link>
          <span aria-hidden="true">/</span>
          <Link href={`/forum/c/${post.community.slug}`}>{post.community.name}</Link>
        </nav>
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
          <TranslateText text={`${post.title}\n\n${post.body}`} language={post.language}>
            <Markdown text={post.body} />
          </TranslateText>
        </div>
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
