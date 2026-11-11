"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { Link } from "@/i18n/navigation";
import { initialFormState } from "@/lib/errors";
import { useKeepValues } from "@/lib/useKeepValues";
import { forgotPasswordAction, resetPasswordAction } from "@/server/actions/auth";

export function ForgotPasswordForm() {
  const t = useTranslations("auth.forgot");
  const [state, action] = useActionState(forgotPasswordAction, initialFormState);
  const keep = useKeepValues(state);
  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} noValidate>
      <h1 className="t-h2">{t("title")}</h1>
      <p className="t-meta" style={{ margin: "8px 0 28px" }}>{t("lead")}</p>
      <FormMessage state={state} success={t("sent")} />
      {state.ok ? null : (
        <>
          <Field id="email" label={t("email")}>
            {(p) => <input {...p} name="email" type="email" className="c-input" autoComplete="email" required />}
          </Field>
          <div style={{ marginTop: 24 }}>
            <SubmitButton pendingLabel={t("pending")} block>{t("submit")}</SubmitButton>
          </div>
        </>
      )}
    </form>
  );
}

export function ResetPasswordForm({ uid, token }: { uid: string; token: string }) {
  const t = useTranslations("auth.reset");
  const [state, action] = useActionState(resetPasswordAction, initialFormState);
  const keep = useKeepValues(state);
  if (state.ok) {
    return (
      <div>
        <h1 className="t-h2">{t("doneTitle")}</h1>
        <p style={{ marginTop: 24 }}>
          <Link className="c-btn c-btn--lg" href="/login">{t("login")}</Link>
        </p>
      </div>
    );
  }
  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} noValidate>
      <h1 className="t-h2">{t("title")}</h1>
      <div style={{ margin: "24px 0" }}>
        <FormMessage state={state} />
      </div>
      <input type="hidden" name="uid" value={uid} />
      <input type="hidden" name="token" value={token} />
      <Field id="password" label={t("password")} help={t("help")} error={state.fields?.password ? t("weak") : undefined}>
        {(p) => <input {...p} name="password" type="password" className="c-input" autoComplete="new-password" minLength={10} required />}
      </Field>
      <div style={{ marginTop: 24 }}>
        <SubmitButton pendingLabel={t("pending")} block>{t("submit")}</SubmitButton>
      </div>
    </form>
  );
}
