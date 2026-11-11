"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { relativeTime } from "@/lib/format";
import type { Conversation, Message, UserSummary } from "@/lib/types";

/** Direct messages. Polls with ?after=<last id> so each poll only transfers new messages. */
export function Inbox({ activeId, viewerId }: { activeId: number | null; viewerId: number }) {
  const t = useTranslations("messages");
  const locale = useLocale();
  const conversations = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<{ results: Conversation[] }>("/messages/conversations"),
    refetchInterval: 20_000,
  });

  return (
    <div className="inbox">
      <nav className="inbox__list" aria-label={t("conversations")}>
        {(conversations.data?.results ?? []).map((c) => (
          <Link key={c.id} href={`/messages/${c.id}`} aria-current={c.id === activeId ? "page" : undefined}>
            <Avatar name={c.other?.display_name || c.other?.username || "?"} src={c.other?.avatar} />
            <span style={{ minWidth: 0 }}>
              <strong style={{ display: "block" }}>{c.other?.display_name || c.other?.username}</strong>
              <span className="inbox__preview">{c.last_body}</span>
            </span>
            <span className="t-meta" style={{ textAlign: "right" }}>
              {c.last_message_at ? relativeTime(c.last_message_at, locale) : ""}
              {c.unread ? <span className="c-badge c-badge--alert" style={{ display: "flex", marginTop: 4 }}>{c.unread}</span> : null}
            </span>
          </Link>
        ))}
        {conversations.data?.results.length === 0 ? <p className="t-meta" style={{ padding: 16 }}>{t("empty")}</p> : null}
      </nav>
      {activeId ? <Thread id={activeId} viewerId={viewerId} /> : (
        <div className="thread" style={{ placeItems: "center", display: "grid" }}>
          <p className="t-meta">{t("pick")}</p>
        </div>
      )}
    </div>
  );
}

function Thread({ id, viewerId }: { id: number; viewerId: number }) {
  const t = useTranslations("messages");
  const te = useTranslations("errors");
  const [messages, setMessages] = useState<Message[]>([]);
  const [other, setOther] = useState<UserSummary | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const lastId = useRef(0);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    lastId.current = 0;
    setMessages([]);
    async function poll() {
      const after = lastId.current ? `?after=${lastId.current}` : "";
      const res = await api<{ conversation: { other: UserSummary | null }; results: Message[] }>(
        `/messages/conversations/${id}/messages${after}`,
      ).catch(() => null);
      if (!res || cancelled) return;
      setOther(res.conversation.other);
      if (res.results.length) {
        lastId.current = res.results[res.results.length - 1]!.id;
        setMessages((m) => [...m, ...res.results]);
      }
    }
    void poll();
    const timer = setInterval(poll, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [id]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [messages]);

  async function send(e: FormEvent) {
    e.preventDefault();
    const body = draft.trim();
    if (!body) return;
    setDraft("");
    try {
      const msg = await api<Message>(`/messages/conversations/${id}/messages`, { method: "POST", json: { body } });
      lastId.current = Math.max(lastId.current, msg.id);
      setMessages((m) => [...m, msg]);
    } catch (err) {
      setDraft(body);
      setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    }
  }

  return (
    <section className="thread" aria-label={other?.display_name || other?.username || ""}>
      <div className="thread__head">
        {other ? <Link href={`/u/${other.username}`}>{other.display_name || other.username}</Link> : null}
      </div>
      <div className="thread__log" ref={logRef} aria-live="polite">
        {messages.map((m) => (
          <p key={m.id} className={m.sender === viewerId ? "bubble bubble--mine" : "bubble"}>{m.body}</p>
        ))}
      </div>
      <form className="thread__form" onSubmit={send}>
        <label htmlFor="dm-input" className="u-visually-hidden">{t("placeholder")}</label>
        <input id="dm-input" className="c-input" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={t("placeholder")} maxLength={4000} />
        <button className="c-btn" type="submit" disabled={!draft.trim()}>{t("send")}</button>
      </form>
      {error ? <p className="c-error" role="alert" style={{ padding: "0 16px 12px" }}>{error}</p> : null}
    </section>
  );
}
