import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { WeeklyReader } from "@/components/language/WeeklyReader";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import { ApiError } from "@/lib/errors";
import type { WeeklyDetail } from "@/lib/language";
import { backend } from "@/server/backend";

type Params = { locale: string; week: string };
type Search = { mode?: string };

async function load(week: string, mode: string): Promise<WeeklyDetail | null> {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(week)) return null;
  try {
    return await backend<WeeklyDetail>(`/language/weekly/${week}?mode=${mode === "guided" ? "guided" : "full_text"}`, {
      auth: false, revalidate: 3600,
    });  // prettier-ignore
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

export async function generateMetadata({ params, searchParams }: { params: Promise<Params>; searchParams: Promise<Search> }): Promise<Metadata> {
  const [{ locale, week }, { mode = "full_text" }] = await Promise.all([params, searchParams]);
  const detail = await load(week, mode).catch(() => null);
  if (!detail) return {};
  // The Chinese site names the page in Chinese; the English headline stays in the article itself
  if (locale === "zh") {
    const t = await getTranslations({ locale, namespace: "language.reader" });
    return { title: t("metaTitle", { week }), description: detail.summary?.zh || undefined };
  }
  return { title: detail.title, description: detail.summary?.en || undefined };
}

export default async function WeeklyReaderPage({ params, searchParams }: { params: Promise<Params>; searchParams: Promise<Search> }) {
  const [{ locale, week }, { mode = "full_text" }] = await Promise.all([params, searchParams]);
  setRequestLocale(locale);
  const [t, detail] = await Promise.all([getTranslations("language.reader"), load(week, mode)]);
  if (!detail) notFound();
  const by = [detail.author ? t("by", { author: detail.author }) : "", detail.source].filter(Boolean).join(" · ");
  return (
    <>
      <PageHead title={detail.title} lead={by} crumbs={<Link href="/language">{t("back")}</Link>} />
      <div className="reader-field">
        <div className="l-container">
          <WeeklyReader detail={detail} />
        </div>
      </div>
    </>
  );
}
