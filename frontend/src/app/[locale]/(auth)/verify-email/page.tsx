import { getTranslations, setRequestLocale } from "next-intl/server";

import { AuthShell } from "@/components/auth/AuthShell";
import { SessionRefresh } from "@/components/auth/SessionRefresh";
import { Link } from "@/i18n/navigation";
import { ApiError } from "@/lib/errors";
import { backend } from "@/server/backend";

export default async function VerifyEmailPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ token?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { token } = await searchParams;
  const t = await getTranslations("auth.verify");

  let outcome: "ok" | "expired" | "invalid" = "invalid";
  if (token) {
    try {
      await backend("/auth/verify-email", { method: "POST", body: { token }, auth: false });
      outcome = "ok";
    } catch (err) {
      outcome = err instanceof ApiError && err.code === "token_expired" ? "expired" : "invalid";
    }
  }

  return (
    <AuthShell>
      {outcome === "ok" ? <SessionRefresh /> : null}
      <h1 className="t-h2">{t(`${outcome}.title`)}</h1>
      <p className="t-lead" style={{ marginTop: 12 }}>{t(`${outcome}.body`)}</p>
      <p style={{ marginTop: 28 }}>
        <Link className="c-btn c-btn--lg" href={outcome === "ok" ? "/account" : "/account/settings"}>
          {t(`${outcome}.cta`)}
        </Link>
      </p>
    </AuthShell>
  );
}
