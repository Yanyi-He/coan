import { setRequestLocale } from "next-intl/server";

import { AuthShell } from "@/components/auth/AuthShell";
import { ResetPasswordForm } from "@/components/auth/PasswordForms";

export default async function ResetPasswordPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ uid?: string; token?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { uid = "", token = "" } = await searchParams;
  return (
    <AuthShell>
      <ResetPasswordForm uid={uid} token={token} />
    </AuthShell>
  );
}
