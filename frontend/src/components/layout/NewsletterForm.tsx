"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

export function NewsletterForm() {
  const t = useTranslations("footer");
  const [done, setDone] = useState(false);

  if (done) return <p role="status">{t("newsletterThanks")}</p>;
  return (
    <form
      className="newsletter"
      onSubmit={(e) => {
        e.preventDefault();
        // Newsletter provider is configured by the operations team; until then we only acknowledge.
        setDone(true);
      }}
    >
      <label htmlFor="newsletter-email" className="u-visually-hidden">
        {t("email")}
      </label>
      <input id="newsletter-email" className="c-input" type="email" required placeholder={t("email")} autoComplete="email" />
      <button className="c-btn c-btn--on-dark" type="submit">
        {t("subscribe")}
      </button>
    </form>
  );
}
