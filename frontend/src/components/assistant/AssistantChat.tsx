"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, type KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { Link, useRouter } from "@/i18n/navigation";
import { api, readEventStream } from "@/lib/api";
import { Markdown } from "@/lib/markdown";
import { savePendingQuestion, takePendingQuestion } from "@/lib/pendingQuestion";
import type { AgentSession, AgentTurn, Citation } from "@/lib/types";

import { TurnTrace, type Trace } from "./TurnTrace";

interface ChatTurn {
  key: string;
  query: string;
  answer: string;
  citations: Citation[];
  trace: Trace;
  turnId: number | null;
  rating: number | null;
  streaming: boolean;
  /** Set when today's model budget is spent and the answer comes from the guides alone. */
  /** Answered from the guides alone: the site's model budget or this member's daily allowance ran out. */
  offline?: "site" | "member";
  error?: string;
}

const emptyTrace = (): Trace => ({ arm: null, probs: {}, intents: [], sources: [], tools: [], subquestions: [] });

export function AssistantChat({ signedIn, initialQuery }: { signedIn: boolean; initialQuery?: string }) {
  const t = useTranslations("assistant");
  const tc = useTranslations("common");
  const locale = useLocale() as "zh" | "en";
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState("");
  const router = useRouter();
  const signInHref = `/login?next=${encodeURIComponent("/assistant/settlement")}`;
  // A visitor's question waits in sessionStorage while they sign in, then is asked on return.
  const askAfterSignIn = (question: string) => {
    savePendingQuestion(question);
    router.push(signInHref);
  };
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const autoAsked = useRef(false);

  const sessions = useQuery({
    queryKey: ["agent-sessions"],
    queryFn: () => api<{ results: AgentSession[] }>("/agent/sessions"),
    enabled: signedIn,
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  const patch = useCallback((key: string, fn: (turn: ChatTurn) => ChatTurn) => {
    setTurns((all) => all.map((turn) => (turn.key === key ? fn(turn) : turn)));
  }, []);

  const ask = useCallback(
    async (question: string) => {
      const query = question.trim();
      if (!query || busy) return;
      setBusy(true);
      setDraft("");
      const key = crypto.randomUUID();
      setTurns((all) => [
        ...all,
        { key, query, answer: "", citations: [], trace: emptyTrace(), turnId: null, rating: null, streaming: true },
      ]);

      try {
        let id = sessionId;
        if (!id) {
          id = (await api<AgentSession>("/agent/sessions", { method: "POST", json: { lang: locale } })).id;
          setSessionId(id);
        }
        abortRef.current = new AbortController();
        const res = await fetch(`/api/bff/agent/sessions/${id}/ask`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
          body: JSON.stringify({ query, lang: locale }),
          signal: abortRef.current.signal,
        });
        if (!res.ok) throw new Error(res.status === 429 ? "rate" : "http");

        for await (const { event, data } of readEventStream(res)) {
          switch (event) {
            case "plan":
              patch(key, (tr) => ({
                ...tr,
                trace: { ...tr.trace, arm: data.arm as string, probs: data.probs as Record<string, number>, intents: data.intents as string[] },
              }));
              break;
            case "subquestions":
              patch(key, (tr) => ({ ...tr, trace: { ...tr.trace, subquestions: data.items as string[] } }));
              break;
            case "retrieval":
              patch(key, (tr) => ({ ...tr, trace: { ...tr.trace, sources: data.sources as Trace["sources"] } }));
              break;
            case "tool":
              patch(key, (tr) => ({
                ...tr,
                trace: { ...tr.trace, tools: [...tr.trace.tools, { name: data.name as string, results: data.results as number }] },
              }));
              break;
            case "token":
              patch(key, (tr) => ({ ...tr, answer: tr.answer + (data.text as string) }));
              break;
            case "replace":
              patch(key, (tr) => ({ ...tr, answer: data.text as string, trace: { ...tr.trace, revised: true } }));
              break;
            case "citations":
              patch(key, (tr) => ({ ...tr, citations: data.items as Citation[] }));
              break;
            case "done":
              patch(key, (tr) => ({
                ...tr,
                turnId: data.turn_id as number,
                streaming: false,
                trace: { ...tr.trace, critic: data.critic as Trace["critic"], latencyMs: data.latency_ms as number,
                  policyVersion: data.policy_version as number },
              }));
              break;
            case "notice":
              if (data.code === "daily_limit") patch(key, (tr) => ({ ...tr, offline: "site" }));
              if (data.code === "user_daily_limit") patch(key, (tr) => ({ ...tr, offline: "member" }));
              break;
            case "error":
              patch(key, (tr) => ({
                ...tr,
                streaming: false,
                error: data.code === "daily_limit" ? t("errors.dailyLimit") : t("errors.unavailable"),
              }));
              break;
          }
        }
        void queryClient.invalidateQueries({ queryKey: ["agent-sessions"] });
      } catch (err) {
        const aborted = err instanceof DOMException && err.name === "AbortError";
        patch(key, (tr) => ({
          ...tr,
          streaming: false,
          error: aborted ? t("errors.stopped") : (err as Error).message === "rate" ? t("errors.rate") : t("errors.unavailable"),
        }));
      } finally {
        patch(key, (tr) => ({ ...tr, streaming: false }));
        setBusy(false);
        abortRef.current = null;
      }
    },
    [busy, locale, patch, queryClient, sessionId, t],
  );

  // A question from a link, or one carried over a sign-in, is asked once the member is signed in.
  useEffect(() => {
    if (autoAsked.current) return;
    autoAsked.current = true;
    if (!signedIn) {
      if (initialQuery) savePendingQuestion(initialQuery);
      return;
    }
    const question = initialQuery || takePendingQuestion();
    if (question) void ask(question);
  }, [ask, initialQuery, signedIn]);

  async function openSession(id: number) {
    const data = await api<AgentSession & { turns: AgentTurn[] }>(`/agent/sessions/${id}`);
    setSessionId(id);
    setTurns(
      data.turns.map((turn) => ({
        key: `t${turn.id}`,
        query: turn.query,
        answer: turn.answer,
        citations: turn.citations,
        trace: { ...emptyTrace(), arm: turn.arm, critic: turn.critic as Trace["critic"], revised: turn.revised },
        turnId: turn.id,
        rating: turn.rating,
        streaming: false,
      })),
    );
  }

  function newChat() {
    abortRef.current?.abort();
    setSessionId(null);
    setTurns([]);
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(draft);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void ask(draft);
    }
  }

  const starters = t.raw("starters") as { q: string; topic: string }[];
  const otherLang = locale === "en" ? "zh" : "en";
  const otherSessions = (sessions.data?.results ?? []).filter((s) => s.lang === otherLang).length;

  return (
    <div className="assistant">
      <aside className="assistant__sidebar" aria-label={t("history")}>
        {signedIn ? (
          <>
            <button type="button" className="c-btn c-btn--block" onClick={newChat}>
              <Icon name="plus" size={16} /> {t("newChat")}
            </button>
            <h2 className="t-meta" style={{ padding: "8px 12px 0" }}>{t("history")}</h2>
            <ul className="assistant__sessions">
              {(sessions.data?.results ?? []).filter((s) => s.lang === locale).map((s) => (
                <li key={s.id}>
                  <button type="button" aria-current={s.id === sessionId} onClick={() => openSession(s.id)}>
                    {s.title || t("untitled")}
                  </button>
                </li>
              ))}
            </ul>
            {/* Conversations held in the other language are listed on that language's site */}
            {otherLang && otherSessions ? (
              <Link className="c-link t-small" href="/assistant/settlement" locale={otherLang} style={{ padding: "0 12px" }}>
                {t("otherLanguageSessions", { n: otherSessions, language: tc(`languageNames.${otherLang}`) })}
              </Link>
            ) : null}
          </>
        ) : (
          <div className="l-stack">
            <p className="t-meta">{t("guestSidebar")}</p>
            <Link className="c-btn c-btn--primary c-btn--block" href="/register">{t("join")}</Link>
          </div>
        )}
        <div style={{ marginTop: "auto" }}>
          <Link className="c-link t-small" href="/assistant/how-it-works">{t("howItLearns")}</Link>
        </div>
      </aside>

      <section className="assistant__main" aria-label={t("title")}>
        <div className="chat-log" aria-live="polite">
          {turns.length === 0 ? (
            <div className="chat-intro">
              <div className="starter-grid">
                {starters.map((s) => (
                  <button key={s.q} type="button" onClick={() => (signedIn ? void ask(s.q) : askAfterSignIn(s.q))}>
                    <small>{s.topic}</small>
                    {s.q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            turns.map((turn) => <TurnView key={turn.key} turn={turn} onRated={(rating) => patch(turn.key, (tr) => ({ ...tr, rating }))} />)
          )}
          <div ref={endRef} />
        </div>

        <div className="composer-bar">
          {signedIn ? (
            <form onSubmit={onSubmit}>
              <label htmlFor="assistant-input" className="u-visually-hidden">{t("placeholder")}</label>
              <textarea id="assistant-input" rows={1} value={draft} placeholder={t("placeholder")} maxLength={2000}
                onChange={(e) => setDraft(e.target.value)} onKeyDown={onKeyDown} />
              {busy ? (
                <button type="button" className="c-btn c-btn--secondary" onClick={() => abortRef.current?.abort()}>{t("stop")}</button>
              ) : (
                <button type="submit" className="c-btn c-btn--primary" disabled={!draft.trim()}>
                  <Icon name="send" size={16} /> {t("send")}
                </button>
              )}
            </form>
          ) : (
            <div className="c-notice" style={{ maxWidth: 820, margin: "0 auto" }}>
              {t("signInPrompt")}{" "}
              <Link className="c-link" href={signInHref}>
                {t("signIn")}
              </Link>
            </div>
          )}
          <p className="composer-bar__note">{t("disclaimer")}</p>
        </div>
      </section>
    </div>
  );
}

function TurnView({ turn, onRated }: { turn: ChatTurn; onRated: (rating: number) => void }) {
  const t = useTranslations("assistant");
  const locale = useLocale();

  const sourceHref = (c: Citation) => (c.url.startsWith("/") ? `/${locale}${c.url}` : c.url);
  const clickCitation = (c: Citation) => {
    if (turn.turnId) void api(`/agent/turns/${turn.turnId}/signal`, { method: "POST", json: { type: "citation_click" } }).catch(() => undefined);
    return c;
  };

  return (
    <>
      <div className="msg-user">{turn.query}</div>
      <div className="msg-assistant">
        <TurnTrace trace={turn.trace} streaming={turn.streaming} />
        {turn.offline ? (
          <p className="c-notice" role="status">{t(turn.offline === "member" ? "notice.memberLimit" : "notice.dailyLimit")}</p>
        ) : null}
        <div className="msg-assistant__body prose" data-streaming={turn.streaming && Boolean(turn.answer)}>
          {turn.answer ? (
            <Markdown
              text={turn.answer}
              onCite={(n) => {
                const c = turn.citations.find((x) => x.n === n);
                return c ? (
                  <a className="cite" href={sourceHref(c)} target={c.url.startsWith("/") ? undefined : "_blank"}
                    rel="noopener noreferrer" onClick={() => clickCitation(c)} title={c.title}>
                    {n}
                  </a>
                ) : (
                  <span className="cite">{n}</span>
                );
              }}
            />
          ) : turn.streaming ? (
            <p className="t-meta">{t("thinking")}</p>
          ) : null}
          {turn.error ? <p className="c-notice c-notice--error" role="alert">{turn.error}</p> : null}
        </div>
        {turn.citations.length ? (
          <div>
            <h3 className="t-meta" style={{ marginBottom: 6 }}>{t("sources")}</h3>
            <ol className="sources">
              {turn.citations.map((c) => (
                <li key={c.n}>
                  <a href={sourceHref(c)} target={c.url.startsWith("/") ? undefined : "_blank"} rel="noopener noreferrer"
                    onClick={() => clickCitation(c)}>
                    <span className="cite">{c.n}</span>
                    {c.title}
                    {c.url.startsWith("http") ? <Icon name="external" size={12} /> : null}
                  </a>
                </li>
              ))}
            </ol>
          </div>
        ) : null}
        {turn.turnId ? <Feedback turnId={turn.turnId} rating={turn.rating} onRated={onRated} /> : null}
      </div>
    </>
  );
}

function Feedback({ turnId, rating, onRated }: { turnId: number; rating: number | null; onRated: (r: number) => void }) {
  const t = useTranslations("assistant.feedback");
  const [reason, setReason] = useState<string | null>(null);
  const [thanks, setThanks] = useState(false);

  async function send(value: 1 | -1, reasons: string[] = []) {
    onRated(value);
    await api(`/agent/turns/${turnId}/feedback`, { method: "POST", json: { rating: value, reasons } }).catch(() => undefined);
    setThanks(true);
  }

  return (
    <div className="feedback">
      <span>{thanks ? t("thanks") : t("prompt")}</span>
      <button type="button" className="c-btn c-btn--quiet c-btn--sm" aria-pressed={rating === 1} onClick={() => send(1, ["helpful"])}
        aria-label={t("helpful")}>
        <Icon name="thumbUp" size={16} />
      </button>
      <button type="button" className="c-btn c-btn--quiet c-btn--sm" aria-pressed={rating === -1}
        onClick={() => { setReason("open"); void send(-1); }} aria-label={t("notHelpful")}>
        <Icon name="thumbDown" size={16} />
      </button>
      {reason === "open" ? (
        <span className="l-cluster" style={{ ["--cluster" as string]: "6px" }}>
          {(["wrong", "outdated", "unclear", "not_relevant", "too_long"] as const).map((r) => (
            <button key={r} type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={() => { setReason(r); void send(-1, [r]); }}>
              {t(`reasons.${r}`)}
            </button>
          ))}
        </span>
      ) : null}
    </div>
  );
}
