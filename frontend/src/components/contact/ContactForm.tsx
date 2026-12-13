"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { Turnstile } from "@/components/ui/Turnstile";
import { CONTACT_MESSAGE_MAX, CONTACT_TOPICS, type ContactTopic } from "@/lib/contact";
import { initialFormState } from "@/lib/errors";
import { useKeepValues } from "@/lib/useKeepValues";
import { sendContactAction } from "@/server/actions/contact";

export function ContactForm({
  defaults,
  initialTopic,
}: {
  defaults?: { name?: string; email?: string };
  initialTopic?: ContactTopic;
}) {
  const t = useTranslations("contact.form");
  const [state, action] = useActionState(sendContactAction, initialFormState);
  const keep = useKeepValues(state);
  const err = (name: string) => (state.fields?.[name] ? t("invalid") : undefined);

  if (state.ok) {
    return (
      <p className="c-notice c-notice--success apply__done" role="status">
        {t("success")}
      </p>
    );
  }

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="apply__form" noValidate>
      <FormMessage state={state} />
      <div className="c-field-row">
        <Field id="c-name" label={t("name")} error={err("name")}>
          {(p) => (
            <input {...p} name="name" className="c-input" autoComplete="name" required maxLength={80}
              defaultValue={defaults?.name} />
          )}
        </Field>
        <Field id="c-email" label={t("email")} error={err("email")}>
          {(p) => (
            <input {...p} name="email" type="email" className="c-input" autoComplete="email" required
              defaultValue={defaults?.email} />
          )}
        </Field>
      </div>
      <Field id="c-topic" label={t("topic")} error={err("topic")}>
        {(p) => (
          <select {...p} name="topic" className="c-input" defaultValue={initialTopic ?? "general"}>
            {CONTACT_TOPICS.map((k) => (
              <option key={k} value={k}>{t(`topics.${k}`)}</option>
            ))}
          </select>
        )}
      </Field>
      <Field id="c-message" label={t("message")} help={t("messageHint")} error={err("message")}>
        {(p) => <textarea {...p} name="message" className="c-input" rows={7} required maxLength={CONTACT_MESSAGE_MAX} />}
      </Field>
      {/* Honeypot: hidden from people and from assistive technology */}
      <div className="contact-trap" aria-hidden="true">
        <label htmlFor="c-website">{t("website")}</label>
        <input id="c-website" name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>
      <label className="choice choice--consent">
        <input type="checkbox" name="consent" required aria-invalid={err("consent") ? true : undefined} />
        <span>{t("consent")}</span>
      </label>
      {err("consent") ? <p className="c-error" role="alert">{err("consent")}</p> : null}
      <Turnstile action="contact" resetKey={state} />
      <div className="apply__actions">
        <SubmitButton pendingLabel={t("sending")}>{t("submit")}</SubmitButton>
      </div>
    </form>
  );
}
