"use client";

import { useTranslations } from "next-intl";

import type { FormState } from "@/lib/errors";

/** Turns a server-action FormState into a localised notice. */
export function FormMessage({ state, success }: { state: FormState; success?: string }) {
  const t = useTranslations("errors");
  if (state.ok && success) {
    return (
      <p className="c-notice c-notice--success" role="status">
        {success}
      </p>
    );
  }
  if (state.ok || !state.code) return null;
  const known = t.has(`codes.${state.code}`);
  return (
    <p className="c-notice c-notice--error" role="alert">
      {known ? t(`codes.${state.code}`) : state.code === "validation_error" ? t("validation") : t("generic")}
    </p>
  );
}
