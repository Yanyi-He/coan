import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ProfileForm } from "@/components/mentorship/ProfileForm";
import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";
import type { Me, MentorshipProfile } from "@/lib/types";
import { backendOrNull } from "@/server/backend";
import { getSession } from "@/server/session";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "mentorship.form" });
  return { title: t("pageTitle"), robots: { index: false } };
}

export default async function ApplyPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ role?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { role: raw } = await searchParams;
  const role = raw === "mentor" ? "mentor" : "mentee";
  const [t, tm, session, existing] = await Promise.all([
    getTranslations("mentorship.form"),
    getTranslations("mentorship"),
    getSession(),
    backendOrNull<MentorshipProfile>(`/mentorship/profile/${role}`),
  ]);
  // Fresh account data so the nickname and avatar on the form match what is saved
  const me = session ? ((await backendOrNull<Me>("/me")) ?? session.user) : null;

  return (
    <>
      <PageHead
        title={role === "mentor" ? t("titleMentor") : t("titleMentee")}
        lead={role === "mentor" ? t("leadMentor") : t("leadMentee")}
        crumbs={<Link href="/mentorship">{tm("title")}</Link>}
        actions={
          <nav className="c-tabs" aria-label={t("roleSwitch")}>
            <Link href="/mentorship/apply?role=mentee" aria-current={role === "mentee" ? "page" : undefined}>{tm("roles.mentee.short")}</Link>
            <Link href="/mentorship/apply?role=mentor" aria-current={role === "mentor" ? "page" : undefined}>{tm("roles.mentor.short")}</Link>
          </nav>
        }
      />
      <div className="l-container l-section--tight" style={{ maxWidth: 960 }}>
        <ProfileForm key={role} role={role} existing={existing}
          defaults={{ city: session?.user.city ?? "", province: session?.user.province ?? "" }}
          me={me ? { username: me.username, display_name: me.display_name, name_latin: me.name_latin ?? "", avatar: me.avatar, avatar_preset: me.avatar_preset ?? "" } : null} />
      </div>
    </>
  );
}
