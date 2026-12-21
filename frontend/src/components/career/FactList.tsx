"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { api } from "@/lib/api";
import type { Fact } from "@/lib/career";

/** Rows shown before "show all" */
const SHOWN = 4;
const HAN = /\p{Script=Han}/u;

/** What the member confirmed about their own experience. Later reviews use it until they delete it. */
export function FactList({ initial }: { initial: Fact[] }) {
  const t = useTranslations("assistant.career.tailor.facts");
  const te = useTranslations("errors");
  const locale = useLocale();
  const [facts, setFacts] = useState(initial);
  const [failed, setFailed] = useState(false);
  const [all, setAll] = useState(false);

  async function remove(fact: Fact) {
    setFailed(false);
    try {
      await api(`/career/facts/${fact.id}`, { method: "DELETE" });
      setFacts((kept) => kept.filter((f) => f.id !== fact.id));
    } catch {
      setFailed(true);
    }
  }

  if (!facts.length) return null;
  return (
    <section className="cr-history" aria-labelledby="cr-facts-h">
      <div className="l-container">
        <h2 id="cr-facts-h" className="cr-h2">{t("title")}</h2>
        {failed ? <p className="c-notice c-notice--error" role="alert">{te("generic")}</p> : null}
        <ul className="cr-history__list">
          {(all ? facts : facts.slice(0, SHOWN)).map((fact) => {
            // A question was asked in the language of its review; in the other interface the résumé line stands for it
            const readable = HAN.test(fact.question) === (locale === "zh") ? fact.question : "";
            const subject = fact.keyword || readable || fact.about;
            const lang = (text: string) => (HAN.test(text) ? "zh" : "en");
            return (
              <li key={fact.id} className="cr-history__row cr-fact">
                <span>
                  <span className="cr-history__title" lang={lang(subject)}>{subject}</span>
                  {fact.text && fact.text !== subject ? <span className="cr-fact__text" lang={lang(fact.text)}>{fact.text}</span> : null}
                </span>
                <button type="button" className="c-btn c-btn--quiet c-btn--sm" aria-label={t("deleteOne", { subject })} onClick={() => remove(fact)}>
                  {t("delete")}
                </button>
              </li>
            );
          })}
        </ul>
        {!all && facts.length > SHOWN ? (
          <button type="button" className="c-btn c-btn--secondary c-btn--sm cr-fact__more" onClick={() => setAll(true)}>
            {t("showAll", { count: facts.length })}
          </button>
        ) : null}
      </div>
    </section>
  );
}
