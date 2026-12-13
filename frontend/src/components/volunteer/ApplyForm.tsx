"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { Turnstile } from "@/components/ui/Turnstile";
import { ResumeField } from "@/components/volunteer/ResumeField";
import { initialFormState } from "@/lib/errors";
import { AVAILABILITY_OPTIONS, LANGUAGE_OPTIONS, VOLUNTEER_ROLES, type VolunteerRole } from "@/lib/volunteer";
import { useKeepValues } from "@/lib/useKeepValues";
import { applyVolunteerAction } from "@/server/actions/volunteer";

export function ApplyForm({ initialRole }: { initialRole?: VolunteerRole }) {
  const t = useTranslations("volunteer");
  const [state, action] = useActionState(applyVolunteerAction, initialFormState);
  const keep = useKeepValues(state);
  const err = (name: string) => (state.fields?.[name] ? t("form.invalid") : undefined);
  const resumeErr = state.fields?.resume ? t("form.resumeError") : undefined;

  if (state.ok) {
    return (
      <p className="c-notice c-notice--success apply__done" role="status">
        {t("form.success")}
      </p>
    );
  }

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="apply__form" encType="multipart/form-data" noValidate>
      <FormMessage state={state} />
      <div className="c-field-row">
        <Field id="v-name" label={t("form.name")} error={err("name")}>
          {(p) => <input {...p} name="name" className="c-input" autoComplete="name" required maxLength={80} />}
        </Field>
        <Field id="v-email" label={t("form.email")} error={err("email")}>
          {(p) => <input {...p} name="email" type="email" className="c-input" autoComplete="email" required />}
        </Field>
      </div>
      <div className="c-field-row">
        <Field id="v-phone" label={t("form.phone")} optional optionalLabel={t("form.optional")} error={err("phone")}>
          {(p) => <input {...p} name="phone" type="tel" className="c-input" autoComplete="tel" maxLength={32} />}
        </Field>
        <Field id="v-city" label={t("form.city")} optional optionalLabel={t("form.optional")} error={err("city")}>
          {(p) => <input {...p} name="city" className="c-input" autoComplete="address-level2" maxLength={80} />}
        </Field>
      </div>

      <fieldset className="c-fieldset" aria-describedby="v-roles-hint" aria-invalid={err("roles") ? true : undefined}>
        <legend className="c-label">{t("form.roles")}</legend>
        <p className="c-help" id="v-roles-hint">{t("form.rolesHint")}</p>
        <div className="choice-grid">
          {VOLUNTEER_ROLES.map((r) => (
            <label key={r} className="choice">
              <input type="checkbox" name="roles" value={r} defaultChecked={r === initialRole} />
              <span>{t(`roles.${r}.title`)}</span>
            </label>
          ))}
        </div>
        {err("roles") ? <p className="c-error" role="alert">{err("roles")}</p> : null}
      </fieldset>

      <ResumeField error={resumeErr} />

      <div className="c-field-row">
        <fieldset className="c-fieldset">
          <legend className="c-label">{t("form.languages")}</legend>
          <div className="choice-list">
            {LANGUAGE_OPTIONS.map((o) => (
              <label key={o} className="choice">
                <input type="radio" name="languages" value={o} defaultChecked={o === "both"} required />
                <span>{t(`form.languageOptions.${o}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="c-fieldset">
          <legend className="c-label">{t("form.availability")}</legend>
          <div className="choice-list">
            {AVAILABILITY_OPTIONS.map((o) => (
              <label key={o} className="choice">
                <input type="radio" name="availability" value={o} defaultChecked={o === "lt3"} required />
                <span>{t(`form.availabilityOptions.${o}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <Field
        id="v-portfolio"
        label={t("form.portfolio")}
        help={t("form.portfolioHint")}
        optional
        optionalLabel={t("form.optional")}
        error={err("portfolio_url")}
      >
        {(p) => <input {...p} name="portfolio_url" type="url" className="c-input" inputMode="url" placeholder="https://" />}
      </Field>

      <label className="choice choice--consent">
        <input type="checkbox" name="consent" required aria-invalid={err("consent") ? true : undefined} />
        <span>{t("form.consent")}</span>
      </label>
      {err("consent") ? <p className="c-error" role="alert">{err("consent")}</p> : null}

      <Turnstile action="volunteer" resetKey={state} />
      <div className="apply__actions">
        <SubmitButton pendingLabel={t("form.sending")}>{t("form.submit")}</SubmitButton>
      </div>
    </form>
  );
}
