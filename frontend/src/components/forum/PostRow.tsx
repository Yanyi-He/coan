import { getLocale, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { relativeTime } from "@/lib/format";
import type { Post } from "@/lib/types";

import { VoteControl } from "./VoteControl";

export async function PostRow({ post }: { post: Post }) {
  const t = await getTranslations("forum");
  const locale = await getLocale();
  return (
    <li className="post-row">
      <VoteControl target="posts" id={post.id} score={post.score} myVote={post.my_vote} />
      <div>
        <div className="post-row__meta">
          <Link href={`/forum/c/${post.community.slug}`} className="community">
            <span className="c-dot" style={{ color: post.community.color }} />
            {post.community.name}
          </Link>
          <span>
            <Link href={`/u/${post.author.username}`}>{post.author.display_name || post.author.username}</Link>
          </span>
          <time dateTime={post.created_at}>{relativeTime(post.created_at, locale)}</time>
          {post.is_pinned ? <span className="c-badge">{t("pinned")}</span> : null}
          {post.kind === "question" ? (
            <span className={post.is_solved ? "c-badge c-badge--community" : "c-badge c-badge--outline"}>
              {post.is_solved ? t("solved") : t("question")}
            </span>
          ) : null}
          {post.flair ? <span className="c-tag">{post.flair}</span> : null}
        </div>
        <h2 className="post-row__title">
          <Link href={`/forum/p/${post.id}`}>{post.title}</Link>
        </h2>
        {post.excerpt ? <p className="post-row__excerpt">{post.excerpt}</p> : null}
        <div className="post-row__actions">
          <Link href={`/forum/p/${post.id}#comments`} className="c-btn c-btn--quiet c-btn--sm">
            {t("comments", { n: post.comment_count })}
          </Link>
          {post.language !== locale ? <span className="c-badge c-badge--outline">{t(`lang.${post.language}`)}</span> : null}
        </div>
      </div>
    </li>
  );
}
