import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PostRow } from "@/components/forum/PostRow";
import { MessageButton } from "@/components/messages/MessageButton";
import { Avatar } from "@/components/ui/Avatar";
import { formatDate } from "@/lib/format";
import type { Paginated, Post, PublicUser } from "@/lib/types";
import { backend, backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";

const load = (username: string) => backendOrNull<PublicUser>(`/users/${encodeURIComponent(username)}`, { auth: false, revalidate: 60 });

export async function generateMetadata({ params }: { params: Promise<{ username: string }> }): Promise<Metadata> {
  const user = await load((await params).username);
  return user ? { title: user.display_name || user.username } : {};
}

export default async function ProfilePage({ params }: { params: Promise<{ locale: string; username: string }> }) {
  const { locale, username } = await params;
  setRequestLocale(locale);
  const [t, ta, tf, user, session] = await Promise.all([getTranslations("profile"), getTranslations("account"), getTranslations("forum"), load(username), getSession()]);
  if (!user) notFound();
  const posts = await backend<Paginated<Post>>(`/forum/posts?author=${encodeURIComponent(user.username)}&sort=new`).catch(() => null);

  return (
    <>
      <header className="page-head">
        <div className="l-container l-cluster" style={{ ["--cluster" as string]: "24px", alignItems: "center" }}>
          <Avatar name={user.display_name || user.username} src={user.avatar} size="lg" />
          <div style={{ flex: 1, minWidth: 240 }}>
            <h1 className="t-h2">{user.display_name || user.username}</h1>
            <p className="t-meta">
              @{user.username} · {user.level ? ta(`levels.${user.level}`) : null} · {t("joined", { date: formatDate(user.date_joined, locale, { day: undefined }) })}
              {user.city ? ` · ${user.city}` : ""}
            </p>
            {user.bio ? <p style={{ marginTop: 8, maxWidth: "60ch" }}>{user.bio}</p> : null}
            {user.machine_translated ? <p className="machine-note">{tf("machineTranslated")}</p> : null}
          </div>
          <dl className="l-cluster" style={{ ["--cluster" as string]: "32px", margin: 0 }}>
            <div><dt className="t-meta">{t("karma")}</dt><dd className="t-h3" style={{ margin: 0 }}>{user.karma}</dd></div>
            <div><dt className="t-meta">{t("posts")}</dt><dd className="t-h3" style={{ margin: 0 }}>{user.post_count}</dd></div>
          </dl>
          {session && session.user.id !== user.id ? <MessageButton username={user.username} /> : null}
        </div>
      </header>
      <div className="l-container l-section--tight" style={{ maxWidth: 960 }}>
        <h2 className="t-h4" style={{ marginBottom: 12 }}>{t("recentPosts")}</h2>
        {posts?.results.length ? (
          <ol className="post-list">{posts.results.map((p) => <PostRow key={p.id} post={p} />)}</ol>
        ) : <p className="t-meta">{t("noPosts")}</p>}
      </div>
    </>
  );
}
