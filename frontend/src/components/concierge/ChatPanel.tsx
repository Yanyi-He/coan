"use client";

import Image from "next/image";
import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useId, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { QUICK, type RouteKey, matchRoutes, routeByKey } from "@/content/concierge";
import { Link, useRouter } from "@/i18n/navigation";
import { savePendingQuestion } from "@/lib/pendingQuestion";

/**
 * The Chat now panel: a greeting, quick topics and a box for questions in the visitor's own words.
 * Step one has no model (docs/DESIGN.md §6): typed questions are matched against the route table in
 * content/concierge.ts and answered with links. Open questions are handed to the settlement advisor
 * through sessionStorage, never the URL. Nothing typed here leaves the browser.
 *
 * A non-modal dialog: focus moves in on open, Escape closes and returns focus to the button, and new
 * replies are announced through a polite live region.
 */

type Reply = { id: number; question: string; kind: "matched" | "settlement" | "none"; routes: RouteKey[] };

const MAX_CHARS = 2000;

export function ChatPanel({ id, open, onClose }: { id: string; open: boolean; onClose: () => void }) {
  const t = useTranslations("concierge");
  const router = useRouter();
  const titleId = useId();
  const [draft, setDraft] = useState("");
  const [replies, setReplies] = useState<Reply[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const nextId = useRef(1);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    const log = logRef.current;
    if (log && replies.length) log.scrollTo({ top: log.scrollHeight });
  }, [replies]);

  function ask(event: FormEvent) {
    event.preventDefault();
    const question = draft.trim().slice(0, MAX_CHARS);
    if (!question) return;
    const routes = matchRoutes(question);
    const kind: Reply["kind"] = routes[0] === "settlement" ? "settlement" : routes.length ? "matched" : "none";
    setReplies((all) => [
      ...all,
      {
        id: nextId.current++,
        question,
        kind,
        routes: kind === "settlement" ? routes.slice(1) : kind === "none" ? ["contact"] : routes,
      },
    ]);
    setDraft("");
  }

  function handOff(question: string) {
    savePendingQuestion(question);
    onClose();
    router.push("/assistant/settlement");
  }

  return (
    <section
      id={id}
      className="concierge-panel"
      role="dialog"
      aria-modal="false"
      aria-labelledby={titleId}
      hidden={!open}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          onClose();
        }
      }}
    >
      <header className="concierge-panel__head">
        <span className="concierge-avatar concierge-avatar--head">
          <Image src="/images/coan/assistant/avatar-96.webp" alt="" width={40} height={40} />
        </span>
        <h2 id={titleId} className="concierge-panel__title">
          {t("title")}
        </h2>
        <button type="button" className="concierge-panel__close" aria-label={t("close")} onClick={onClose}>
          <Icon name="close" size={18} />
        </button>
      </header>

      <div className="concierge-panel__log" ref={logRef}>
        <div className="concierge-greeting">
          <Image
            className="concierge-greeting__art"
            src="/images/coan/assistant/wave.webp"
            alt=""
            width={66}
            height={80}
          />
          <div className="concierge-bubble concierge-bubble--bot">
            <p>{t("greeting")}</p>
            <p className="concierge-bubble__muted">{t("helps")}</p>
          </div>
        </div>

        <ul className="concierge-topics" aria-label={t("topics")}>
          {QUICK.map((key) => {
            const route = routeByKey(key);
            return (
              <li key={key}>
                <Link className="concierge-topic" href={route.href} onClick={onClose}>
                  <Icon name={route.icon} size={18} />
                  <span>{t(`routes.${key}`)}</span>
                </Link>
              </li>
            );
          })}
        </ul>

        <div aria-live="polite" className="concierge-replies">
          {replies.map((reply) => (
            <div key={reply.id} className="concierge-turn">
              <p className="concierge-bubble concierge-bubble--user">
                <span className="u-visually-hidden">{t("you")}: </span>
                {reply.question}
              </p>
              <div className="concierge-bubble concierge-bubble--bot">
                <p>{t(reply.kind)}</p>
                {reply.kind !== "matched" ? (
                  <button type="button" className="concierge-handoff" onClick={() => handOff(reply.question)}>
                    <Icon name="pin" size={18} />
                    <span>{t("handoff")}</span>
                    <Icon name="arrowRight" size={16} className="concierge-route__arrow" />
                  </button>
                ) : null}
                {reply.routes.length ? (
                  <ul className="concierge-routes">
                    {reply.routes.map((key) => {
                      const route = routeByKey(key);
                      return (
                        <li key={key}>
                          <Link className="concierge-route" href={route.href} onClick={onClose}>
                            <Icon name={route.icon} size={18} />
                            <span>{t(`routes.${key}`)}</span>
                            <Icon name="arrowRight" size={16} className="concierge-route__arrow" />
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      </div>

      <form className="concierge-composer" onSubmit={ask}>
        <label className="u-visually-hidden" htmlFor={`${id}-input`}>
          {t("inputLabel")}
        </label>
        <input
          ref={inputRef}
          id={`${id}-input`}
          className="concierge-composer__input"
          type="text"
          autoComplete="off"
          maxLength={MAX_CHARS}
          placeholder={t("placeholder")}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button type="submit" className="concierge-composer__send" aria-label={t("send")} disabled={!draft.trim()}>
          <Icon name="send" size={18} />
        </button>
      </form>
    </section>
  );
}
