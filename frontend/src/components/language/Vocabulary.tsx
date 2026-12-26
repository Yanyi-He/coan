"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";

import type entries from "@/content/words.json";
import { Link } from "@/i18n/navigation";
import { useSession } from "@/lib/useSession";
import { answers, audioPath, replay, schedule, spelling, topics, type Mode, type Review } from "@/lib/vocabulary";
import { useVocabulary } from "./useVocabulary";

export function Vocabulary() {
  const { user, loading } = useSession();
  const t = useTranslations("words");
  return loading ? <p role="status">{t("loading")}</p> : <Deck key={user?.id ?? "guest"} user={user?.id ?? null} />;
}

function Deck({ user }: { user: number | null }) {
  const t = useTranslations("words");
  const locale = useLocale();
  const { events, state, record, retry } = useVocabulary(user);
  const [topic, setTopic] = useState("all");
  const [mode, select] = useState<Mode>("meaning");
  const [now, tick] = useState(Date.now);
  const [pinned, pin] = useState<(typeof entries)[number]>();
  const cards = useMemo(() => replay(events ?? []), [events]);
  const queue = useMemo(() => schedule(cards, now, topic), [cards, now, topic]);
  const deckLabel = topic === "all" ? t("deck") : t(`topics.${topic}`);
  const item = pinned ?? queue.next;
  const upcoming = queue.upcoming && cards.get(queue.upcoming.word);
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);
  if (!events) return <p role="status">{t("loading")}</p>;
  return (
    <div className="pr-grid">
      <section className="pr-sheet">
        <div className="pr-topic">
          <label htmlFor="word-topic">{t("topic")}</label>
          <select id="word-topic" value={topic} onChange={(e) => {
            pin(undefined);
            setTopic(e.target.value);
            tick(Date.now());
          }}>
            <option value="all">{t("all")}</option>
            {topics.map((name) => <option key={name} value={name}>{t(`topics.${name}`)}</option>)}
          </select>
        </div>
        <div className="pr-tabs" role="group" aria-label={t("mode")}>
          {(["meaning", "spelling"] as const).map((m) => (
            <button key={m} aria-pressed={m === mode} onClick={() => select(m)}>
              {t(m)}
            </button>
          ))}
        </div>
        {item ? (
          <Question
            key={topic + item.word + mode}
            entry={item}
            mode={mode}
            known={cards.has(item.word)}
            focus={() => pin(item)}
            grade={(rating) => {
              if (
                record({ event_id: crypto.randomUUID(), word: item.word, mode, at: new Date().toISOString(), rating })
              ) {
                pin(undefined);
                tick(Date.now());
              }
            }}
          />
        ) : (
          <div role="status">
            <h2>{t("caught")}</h2>
            {upcoming && (
              <p>
                {t("next", {
                  date: upcoming.due.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }),
                })}
              </p>
            )}
          </div>
        )}
      </section>
      <aside className="pr-side">
        <p className="pr-kicker">{deckLabel}</p>
        <h2>{t("studied", { count: queue.studied.toLocaleString(locale), total: queue.total.toLocaleString(locale) })}</h2>
        <progress max={queue.total} value={queue.studied} aria-label={deckLabel} />
        <dl className="pr-counts">
          <div>
            <dt>{t("due")}</dt>
            <dd>{queue.due}</dd>
          </div>
          <div>
            <dt>{t("fresh")}</dt>
            <dd>{queue.fresh}</dd>
          </div>
        </dl>
        <p className="pr-note">{t("how")}</p>
        <p role="status">{t(state)}</p>
        {state === "offline" && (
          <button onClick={retry} className="text-link">
            {t("retry")}
          </button>
        )}
        {user === null && (
          <Link className="text-link" href="/login?next=/language/words">
            {t("login")}
          </Link>
        )}
      </aside>
    </div>
  );
}

function Question({
  entry,
  mode,
  known,
  focus,
  grade,
}: {
  entry: (typeof entries)[number];
  mode: Mode;
  known: boolean;
  focus: () => void;
  grade: (rating: Review["rating"]) => void;
}) {
  const t = useTranslations("words");
  const [options] = useState(() => answers(entry.word));
  const [draft, edit] = useState("");
  const [answer, reveal] = useState<string>();
  const [audioError, fail] = useState(false);
  const player = useRef<HTMLAudioElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const correct = answer !== undefined && spelling(answer) === spelling(entry.word);
  useEffect(() => () => player.current?.pause(), []);
  function play(accent: "uk" | "us") {
    fail(false);
    player.current?.pause();
    const sound = new Audio(audioPath(entry.word, accent));
    player.current = sound;
    sound.play().catch(() => {
      if (player.current === sound) fail(true);
    });
  }
  function check(text: string) {
    focus();
    reveal(text);
    heading.current?.focus({ preventScroll: true });
  }
  return (
    <div className="pr-question">
      <p className="pr-kicker">
        {known ? t("review") : t("new")} · {t(`topics.${entry.topic}`)}
      </p>
      <h2 tabIndex={-1} ref={heading} lang="zh">
        {entry.sense.zh}
      </h2>
      <p lang="en">{entry.sense.en}</p>
      {answer === undefined ? (
        <>
          {mode === "meaning" ? (
            <div className="pr-options">
              {options.map((word) => (
                <button key={word} lang="en" onClick={() => check(word)}>
                  {word}
                </button>
              ))}
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (draft.trim()) check(draft.trim());
              }}
            >
              <label htmlFor="spelling">{t("type")}</label>
              <input
                id="spelling"
                spellCheck={false}
                autoCorrect="off"
                autoComplete="off"
                autoCapitalize="off"
                lang="en"
                value={draft}
                onChange={(e) => {
                  focus();
                  edit(e.target.value);
                }}
                maxLength={60}
              />
              <button className="c-btn c-btn--action" disabled={!draft.trim()}>
                {t("check")}
              </button>
            </form>
          )}
          <button className="text-link" onClick={() => check("")}>
            {t("show")}
          </button>
        </>
      ) : (
        <div className="pr-result">
          <p role="status">{correct ? t("correct") : answer ? t("wrong", { answer }) : t("solution")}</p>
          <h3 lang="en">{entry.word}</h3>
          <div className="pr-audio">
            {(["uk", "us"] as const).map((accent) => (
              <button key={accent} onClick={() => play(accent)}>
                <span aria-hidden="true">▶ </span>
                {t(accent)} <span lang="en">{entry[accent]}</span>
              </button>
            ))}
          </div>
          {audioError && <p role="alert">{t("audioError")}</p>}
          <p lang="en">{entry.example.en}</p>
          <p className="pr-note" lang="zh" translate="no">
            {entry.example.zh}
          </p>
          <p>{t("rate")}</p>
          <div className="pr-grades">
            <button className={correct ? "c-btn" : "c-btn c-btn--action"} onClick={() => grade(1)}>
              {t("again")}
            </button>
            {correct && (
              <>
                <button className="c-btn" onClick={() => grade(2)}>
                  {t("hard")}
                </button>
                <button className="c-btn c-btn--action" onClick={() => grade(3)}>
                  {t("good")}
                </button>
                <button className="c-btn" onClick={() => grade(4)}>
                  {t("easy")}
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
