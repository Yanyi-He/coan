import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { PostComposer } from "@/components/forum/PostComposer";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { Community } from "@/lib/types";
import { backend } from "@/server/backend";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "forum.composer" });
  return { title: t("pageTitle"), robots: { index: false } };
}

export default async function SubmitPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ community?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tf, communities, { community }] = await Promise.all([
    getTranslations("forum.composer"),
    getTranslations("forum"),
    backend<Community[]>("/forum/communities", { auth: false, revalidate: 300 }),
    searchParams,
  ]);
  return (
    <>
      <PageHead title={t("pageTitle")} lead={t("lead")} crumbs={<Link href="/forum">{tf("title")}</Link>} />
      <div className="l-container l-section--tight with-aside">
        <PostComposer communities={communities} initialCommunity={community} />
        <aside className="aside-sticky">
          <div className="c-card c-card--pad">
            <h2 className="t-h4">{t("tipsTitle")}</h2>
            <ul className="prose t-small" style={{ marginTop: 8, paddingLeft: "1.1em" }}>
              {(t.raw("tips") as string[]).map((tip) => <li key={tip}>{tip}</li>)}
            </ul>
          </div>
        </aside>
      </div>
    </>
  );
}
