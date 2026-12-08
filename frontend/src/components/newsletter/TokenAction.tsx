"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";

import { SubmitButton } from "@/components/ui/SubmitButton";
import { Link } from "@/i18n/navigation";
import { type FormState, initialFormState } from "@/lib/errors";

type Action = (prev: FormState, form: FormData) => Promise<FormState>;

/**
 * One button that confirms or cancels a subscription. The link in the email only opens this page;
 * nothing changes until the person presses the button, so mail scanners that open links can't
 * subscribe or unsubscribe anyone.
 */
export function TokenAction({ token, action, kind }: { token: string; action: Action; kind: "confirm" | "unsubscribe" }) {
  const t = useTranslations(`newsletter.${kind}`);
  const [state, run] = useActionState(action, initialFormState);

  if (state.ok) {
    return (
      <div className="newsletter-page__result" role="status">
        <p className="c-notice c-notice--success">{t("done")}</p>
        <Link className="text-link" href="/">{t("home")}</Link>
      </div>
    );
  }
  return (
    <form action={run} className="newsletter-page__form">
      <input type="hidden" name="token" value={token} />
      {state.code ? <p className="c-notice c-notice--error" role="alert">{t("invalid")}</p> : null}
      <SubmitButton pendingLabel={t("pending")} variant={kind === "confirm" ? "primary" : "secondary"}>
        {t("button")}
      </SubmitButton>
    </form>
  );
}
