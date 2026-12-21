"use client";

import Image from "next/image";
import { useTranslations } from "next-intl";
import { type FormEvent, useCallback, useEffect, useId, useRef, useState } from "react";
import { preload } from "react-dom";

import { Icon } from "@/components/ui/Icon";
import { Turnstile } from "@/components/ui/Turnstile";
import { QUICK, routeByKey } from "@/content/concierge";
import { Link, useRouter } from "@/i18n/navigation";
import { type Answer, MAX_QUESTION_CHARS, askConcierge, hasPass } from "@/lib/concierge";
import { savePendingQuestion } from "@/lib/pendingQuestion";
import { useSession } from "@/lib/useSession";

/**
 * The Chat now panel: a greeting, quick topics and a box for questions in the visitor's own words.
 * Quick topics are plain links. A typed question goes to the concierge model, which answers in a
 * sentence or two and picks pages by key (docs/DESIGN.md §6.5); when it cannot, lib/concierge.ts matches
 * keywords here in the browser. Settling-in questions are handed to the settlement advisor through
 * sessionStorage, never the URL. The conversation lives in this component only.
 *
 * A non-modal dialog: focus moves in on open, Escape closes and returns focus to the button, and new
 * replies are announced through a polite live region.
 */

type Turn = { id: number; question: string; answer: Answer | null };

/** How long a question waits for the invisible check before going without it. */
const TOKEN_WAIT_MS = 6000;
const THINKING = "/images/coan/assistant/think.webp";

/**
 * The bot check for visitors without an account. The widget reports its token whenever it is ready;
 * `next()` resolves with it, or with null when there is no check here or it takes too long.
 */
function useCheck() {
  const token = useRef<string | null | undefined>(undefined);
  const waiting = useRef<((value: string | null) => void) | null>(null);
  const [uses, setUses] = useState(0);

  const onToken = useCallback((value: string | null) => {
    token.current = value;
    waiting.current?.(value);
    waiting.current = null;
  }, []);

  const next = useCallback(async () => {
    if (token.current === undefined) {
      await new Promise<string | null>((resolve) => {
        waiting.current = resolve;
        window.setTimeout(() => resolve(null), TOKEN_WAIT_MS);
      });
    }
    const value = token.current ?? null;
    if (value) {
      token.current = undefined; // single use: the widget fetches another
      setUses((n) => n + 1);
    }
    return value;
  }, []);

  return { onToken, next, uses };
}

export function ChatPanel({ id, open, onClose }: { id: string; open: boolean; onClose: () => void }) {
  const t = useTranslations("concierge");
  const router = useRouter();
  const titleId = useId();
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const { user, loading } = useSession();
  const { onToken, next, uses } = useCheck();
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const nextId = useRef(1);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  // A new answer starts at the visitor's question, so a long one is read from its first line
  useEffect(() => {
    const last = logRef.current?.querySelector(".concierge-turn:last-child");
    if (last) logRef.current?.scrollTo({ top: (last as HTMLElement).offsetTop - 12 });
  }, [turns]);

  preload(THINKING, { as: "image" }); // so the beaver is there the moment a question is sent
  const waiting = turns.some((turn) => turn.answer === null);

  async function ask(event: FormEvent) {
    event.preventDefault();
    const question = draft.trim().slice(0, MAX_QUESTION_CHARS);
    if (!question || waiting) return;
    const id = nextId.current++;
    const previous = turns.map((turn) => turn.question);
    setTurns((all) => [...all, { id, question, answer: null }]);
    setDraft("");
    const token = user || hasPass() ? null : await next();
    const answer = await askConcierge(question, previous, token);
    setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, answer } : turn)));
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
          {turns.map(({ id: turnId, question, answer }) => (
            <div key={turnId} className="concierge-turn">
              <p className="concierge-bubble concierge-bubble--user">
                <span className="u-visually-hidden">{t("you")}: </span>
                {question}
              </p>
              {answer ? (
                <AnswerBubble answer={answer} onHandOff={() => handOff(question)} onLeave={onClose} />
              ) : (
                <div className="concierge-thinking">
                  <Image src={THINKING} alt="" width={48} height={48} unoptimized />
                  <p>{t("thinking")}</p>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <form className="concierge-composer" onSubmit={(event) => void ask(event)}>
        <label className="u-visually-hidden" htmlFor={`${id}-input`}>
          {t("inputLabel")}
        </label>
        <input
          ref={inputRef}
          id={`${id}-input`}
          className="concierge-composer__input"
          type="text"
          autoComplete="off"
          maxLength={MAX_QUESTION_CHARS}
          placeholder={t("placeholder")}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button type="submit" className="concierge-composer__send" aria-label={t("send")} disabled={!draft.trim() || waiting}>
          <Icon name="send" size={18} />
        </button>
        {!loading && !user ? <Turnstile action="concierge" resetKey={uses} onToken={onToken} /> : null}
        <p className="concierge-composer__notice">{t("aiNotice")}</p>
      </form>
    </section>
  );
}

function AnswerBubble({ answer, onHandOff, onLeave }: { answer: Answer; onHandOff: () => void; onLeave: () => void }) {
  const t = useTranslations("concierge");
  return (
    <div className="concierge-bubble concierge-bubble--bot">
      <p>{answer.text ?? t(answer.kind)}</p>
      {answer.handoff ? (
        <button type="button" className="concierge-handoff" onClick={onHandOff}>
          <Icon name="pin" size={18} />
          <span>{t("handoff")}</span>
          <Icon name="arrowRight" size={16} className="concierge-route__arrow" />
        </button>
      ) : null}
      {answer.routes.length ? (
        <ul className="concierge-routes">
          {answer.routes.map((key) => {
            const route = routeByKey(key);
            return (
              <li key={key}>
                <Link className="concierge-route" href={route.href} onClick={onLeave}>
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
  );
}
