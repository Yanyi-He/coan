"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { resendVerificationAction } from "@/server/actions/auth";

export function ResendVerification() {
  const t = useTranslations("account");
  const [sent, setSent] = useState(false);
  if (sent) return <span role="status">{t("verifySent")}</span>;
  return (
    <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={async () => {
      await resendVerificationAction();
      setSent(true);
    }}>
      {t("verifyResend")}
    </button>
  );
}
