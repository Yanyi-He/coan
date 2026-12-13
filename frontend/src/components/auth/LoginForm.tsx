"use client";

import { useTranslations } from "next-intl";
import { useActionState, useRef } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { Turnstile } from "@/components/ui/Turnstile";
import { Link } from "@/i18n/navigation";
import { initialFormState } from "@/lib/errors";
import { useKeepValues } from "@/lib/useKeepValues";
import { useRefreshSessionOnLeave } from "@/lib/useSession";
import { loginAction } from "@/server/actions/auth";

export function LoginForm({ next }: { next?: string }) {
  const t = useTranslations("auth.login");
  const [state, action] = useActionState(loginAction, initialFormState);
  const keep = useKeepValues(state);
  useRefreshSessionOnLeave();
  const challenged = useRef(false);
  if (state.code === "challenge_required" || state.code === "challenge_failed") challenged.current = true;

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} noValidate>
      <h1 className="t-h2">{t("title")}</h1>
      <p className="t-meta" style={{ marginTop: 8, marginBottom: 32 }}>
        {t("noAccount")} <Link className="c-link" href="/register">{t("register")}</Link>
      </p>
      <FormMessage state={state} />
      <input type="hidden" name="next" value={next ?? ""} />
      <div style={{ marginTop: 16 }}>
        <Field id="username" label={t("username")}>
          {(p) => <input {...p} name="username" className="c-input" autoComplete="username" required />}
        </Field>
        <Field id="password" label={t("password")}>
          {(p) => (
            <input {...p} name="password" type="password" className="c-input" autoComplete="current-password" required />
          )}
        </Field>
      </div>
      <p style={{ margin: "12px 0 28px" }}>
        <Link className="c-link t-small" href="/forgot-password">{t("forgot")}</Link>
      </p>
      {challenged.current ? <Turnstile action="login" resetKey={state} /> : null}
      <SubmitButton pendingLabel={t("pending")} block>
        {t("submit")}
      </SubmitButton>
    </form>
  );
}
