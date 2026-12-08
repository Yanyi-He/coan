"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { useFormStatus } from "react-dom";

import { initialFormState } from "@/lib/errors";
import { subscribeNewsletterAction } from "@/server/actions/newsletter";

/**
 * Footer sign-up for the monthly newsletter. Double opt-in: after submitting, the person gets a
 * confirmation email and is subscribed only once they click it. The consent box starts unticked
 * and its wording is stored with the request (CASL).
 */
export function NewsletterForm() {
  const t = useTranslations("footer");
  const [state, action] = useActionState(subscribeNewsletterAction, initialFormState);
  // Controlled, so a failed attempt doesn't clear what the person typed (React resets form fields after an action).
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);

  if (state.ok) return <p role="status" className="newsletter__done">{t("newsletterCheckEmail")}</p>;

  const fieldError = state.fields?.email ? t("newsletterEmailInvalid") : state.fields?.consent ? t("newsletterConsentNeeded") : null;
  const otherError = !state.ok && state.code && !state.fields?.email && !state.fields?.consent ? t("newsletterFailed") : null;

  return (
    <form className="newsletter" action={action} noValidate>
      <label htmlFor="newsletter-email" className="u-visually-hidden">
        {t("email")}
      </label>
      <input id="newsletter-email" name="email" className="c-input" type="email" required placeholder={t("email")}
        autoComplete="email" aria-invalid={state.fields?.email ? true : undefined}
        value={email} onChange={(e) => setEmail(e.target.value)} />
      {/* Honeypot: hidden from people and from assistive technology */}
      <div className="contact-trap" aria-hidden="true">
        <label htmlFor="newsletter-website">Website</label>
        <input id="newsletter-website" name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>
      <label className="newsletter__consent">
        <input type="checkbox" name="consent" required aria-invalid={state.fields?.consent ? true : undefined}
          checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>{t("newsletterConsent")}</span>
      </label>
      {fieldError || otherError ? <p className="newsletter__error" role="alert">{fieldError ?? otherError}</p> : null}
      <Subscribe label={t("subscribe")} pending={t("subscribing")} />
    </form>
  );
}

function Subscribe({ label, pending }: { label: string; pending: string }) {
  const status = useFormStatus();
  return (
    <button type="submit" className="c-btn c-btn--on-dark" disabled={status.pending} aria-busy={status.pending}>
      {status.pending ? pending : label}
    </button>
  );
}
