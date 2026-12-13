import { connection } from "next/server";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { PageHead } from "@/components/ui/PageHead";
import type { LegalDoc, Text } from "@/content/legal";
import { Link } from "@/i18n/navigation";

/**
 * The privacy policy, terms and accessibility statement share this layout: dates first, a contents
 * list beside the text on wide screens, numbered sections. Rendered per request so the contact
 * address (CONTACT_EMAIL) and the mailing address (ORG_MAILING_ADDRESS) come from the running
 * container, not from the build.
 */
export async function LegalPage({ doc, locale }: { doc: LegalDoc; locale: string }) {
  await connection();
  const t = await getTranslations("legal");
  const lang = locale === "zh" ? "zh" : "en";
  const email = process.env.CONTACT_EMAIL?.trim();
  const address = process.env.ORG_MAILING_ADDRESS?.trim();
  const date = (iso: string) =>
    new Intl.DateTimeFormat(lang === "zh" ? "zh-CN" : "en-CA", { dateStyle: "long", timeZone: "UTC" }).format(
      new Date(`${iso}T00:00:00Z`),
    );
  const contact = email ? (
    <a href={`mailto:${email}`}>{email}</a>
  ) : (
    <Link href="/contact">{t("contactPage")}</Link>
  );

  // `{contact}` becomes the contact link; the regulator's address becomes a link too
  const render = (text: Text): ReactNode[] =>
    text[lang].split(/(\{contact\}|priv\.gc\.ca)/).map((part, i) => {
      if (part === "{contact}") return <span key={i}>{contact}</span>;
      if (part === "priv.gc.ca") return <a key={i} href="https://www.priv.gc.ca/">priv.gc.ca</a>;
      return part;
    });

  return (
    <>
      <PageHead title={doc.title[lang]} />
      <div className="l-container legal">
        <nav className="legal__toc" aria-labelledby="legal-toc">
          <h2 id="legal-toc" className="t-label">{t("contents")}</h2>
          <ol>
            {doc.sections.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`}>{s.title[lang]}</a>
              </li>
            ))}
          </ol>
        </nav>
        <article className="legal__body">
          <p className="legal__dates">
            <span>{t("effective", { date: date(doc.effective) })}</span>
            <span>{t("reviewed", { date: date(doc.reviewed) })}</span>
          </p>
          {doc.sections.map((s, n) => (
            <section key={s.id} id={s.id} className="legal__section" aria-labelledby={`${s.id}-h`}>
              <h2 id={`${s.id}-h`}>
                <span className="legal__num" aria-hidden="true">{n + 1}</span>
                {s.title[lang]}
              </h2>
              {s.blocks.map((b, i) =>
                "p" in b ? (
                  <p key={i}>{render(b.p)}</p>
                ) : (
                  <ul key={i}>
                    {b.list.map((item, j) => (
                      <li key={j}>{render(item)}</li>
                    ))}
                  </ul>
                ),
              )}
              {s.id === "accountability" && address ? (
                <p>
                  {t("mail")}: <span translate="no">{address}</span>
                </p>
              ) : null}
            </section>
          ))}
        </article>
      </div>
    </>
  );
}
