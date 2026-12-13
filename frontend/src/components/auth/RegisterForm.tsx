"use client";

import { useLocale, useTranslations } from "next-intl";
import { useActionState } from "react";

import { AvatarPicker } from "@/components/ui/AvatarPicker";
import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { Turnstile } from "@/components/ui/Turnstile";
import { Link } from "@/i18n/navigation";
import { initialFormState } from "@/lib/errors";
import { useKeepValues } from "@/lib/useKeepValues";
import { useRefreshSessionOnLeave } from "@/lib/useSession";
import { registerAction } from "@/server/actions/auth";

export function RegisterForm({ referral }: { referral?: string }) {
  const t = useTranslations("auth.register");
  const tc = useTranslations("common");
  const locale = useLocale();
  const [state, action] = useActionState(registerAction, initialFormState);
  const keep = useKeepValues(state);
  useRefreshSessionOnLeave();
  const err = (name: string) => (state.fields?.[name] ? t(`errors.${name}`) : undefined);

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} noValidate>
      <h1 className="t-h2">{t("title")}</h1>
      <p className="t-meta" style={{ marginTop: 8, marginBottom: 32 }}>
        {t("haveAccount")} <Link className="c-link" href="/login">{t("login")}</Link>
      </p>
      <FormMessage state={state} />
      <div style={{ marginTop: 16 }}>
        <Field id="email" label={t("email")} error={err("email")}>
          {(p) => <input {...p} name="email" type="email" className="c-input" autoComplete="email" required />}
        </Field>
        <div className="c-field-row">
          <Field id="username" label={t("username")} help={t("usernameHelp")} error={err("username")}>
            {(p) => <input {...p} name="username" className="c-input" autoComplete="username" required />}
          </Field>
          <Field id="display_name" label={t("displayName")} optional optionalLabel={tc("optional")}>
            {(p) => <input {...p} name="display_name" className="c-input" autoComplete="nickname" />}
          </Field>
        </div>
        {/* Optional: without one, the site shows the initials of the nickname */}
        <details className="avatar-optional" open={Boolean(err("avatar_preset"))}>
          <summary>{t("avatarToggle")}</summary>
          <AvatarPicker help={t("avatarHelp")} error={err("avatar_preset")} />
        </details>
        <Field id="password" label={t("password")} help={t("passwordHelp")} error={err("password")}>
          {(p) => (
            <input {...p} name="password" type="password" className="c-input" autoComplete="new-password" minLength={10} required />
          )}
        </Field>
        <Field id="preferred_language" label={t("language")}>
          {(p) => (
            <select {...p} name="preferred_language" className="c-select" defaultValue={locale}>
              <option value="en">{tc("languageNames.en")}</option>
              <option value="zh">{tc("languageNames.zh")}</option>
            </select>
          )}
        </Field>
        <Field id="referral_code" label={t("referral")} optional optionalLabel={tc("optional")}>
          {(p) => <input {...p} name="referral_code" className="c-input" defaultValue={referral} />}
        </Field>
        <label className="c-check" style={{ marginTop: 20 }}>
          <input type="checkbox" name="accept_terms" required />
          <span>{t("terms")}</span>
        </label>
        {err("accept_terms") ? <p className="c-error">{err("accept_terms")}</p> : null}
      </div>
      <Turnstile action="register" resetKey={state} />
      <div style={{ marginTop: 28 }}>
        <SubmitButton pendingLabel={t("pending")} block>
          {t("submit")}
        </SubmitButton>
      </div>
    </form>
  );
}
