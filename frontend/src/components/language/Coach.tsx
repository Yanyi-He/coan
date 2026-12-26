"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { canRecognize, recognize, speak, supportsLocalRecognition } from "@/lib/speech";
import { useSession } from "@/lib/useSession";

const scenes = ["clinic", "interview", "bank", "rental", "chat"] as const;
type Scene = (typeof scenes)[number];
type Entry = { id: string; scenario: Scene; lang: string; count: number; created_at: string };
type Turn = {
  text: string;
  reply: string;
  sample: boolean;
  cefr_estimate: string;
  corrections: { original: string; corrected: string; explanation: string }[];
  better: { said: string; natural: string; note: string }[];
  recurring: string[];
  remember: string[];
};
type Session = Entry & { turns: Turn[]; opening: string };
const base = "/language/coach";

export function Coach() {
  const { user, loading } = useSession();
  const t = useTranslations("practice");
  if (loading) return <p role="status">{t("loading")}</p>;
  return <Studio key={user?.id ?? "guest"} member={user?.id ?? null} verified={!!(user?.email_verified || user?.is_staff)} />;
}

function Studio({ member, verified }: { member: number | null; verified: boolean }) {
  const t = useTranslations("practice");
  const locale = useLocale();
  const account = "?member=" + member;
  const [scene, select] = useState<Scene>("clinic");
  const [active, open] = useState<Session | null>(null);
  const [history, list] = useState<Entry[]>([]);
  const [consent, agree] = useState(false);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [confirm, remove] = useState("");
  const [revision, refresh] = useState(0);
  useEffect(() => {
    if (!member || active) return;
    let stale = false;
    api<Entry[]>(base + account, { cache: "no-store" })
      .then((rows) => {
        if (!stale) list(rows);
      })
      .catch(() => {
        if (!stale) warn(t("loadError"));
      });
    return () => {
      stale = true;
    };
  }, [member, account, active, revision, t]);

  async function request(id = "", json?: object, deleting = false) {
    if (busy) return;
    warn("");
    wait(true);
    try {
      const next = await api<Session>(base + (id ? "/" + id : "") + account, {
        cache: "no-store",
        method: deleting ? "DELETE" : json ? "POST" : "GET",
        json,
      });
      if (deleting) {
        list((items) => items.filter((item) => item.id !== id));
        remove("");
      } else open(next);
    } catch (e) {
      const code = e instanceof ApiError ? e.code : "";
      if (code === "account_changed") {
        window.location.reload();
        return false;
      }
      warn(code === "coach_limit" ? t("limit") : code === "coach_conflict" ? t("conflict") : t("error"));
      return false;
    } finally {
      wait(false);
    }
    return true;
  }

  if (active)
    return (
      <Conversation
        session={active}
        busy={busy}
        error={error}
        leave={() => {
          open(null);
          warn("");
          agree(false);
        }}
        send={(text) => request(active.id, { text, number: active.count + 1 })}
      />
    );

  return (
    <>
      <div className="pr-grid">
        <section className="pr-sheet">
          <h2>{t("choose")}</h2>
          <div className="pr-scenes">
            {scenes.map((key, i) => (
              <button type="button" aria-pressed={scene === key} key={key} onClick={() => select(key)}>
                <span aria-hidden="true">0{i + 1}</span>
                <strong>{t(`scenes.${key}`)}</strong>
                <span aria-hidden="true">{scene === key ? "✓" : ""}</span>
              </button>
            ))}
          </div>
        </section>
        <section className="pr-side">
          <p className="pr-kicker">{t("goal")}</p>
          <h2>{t(`goals.${scene}`)}</h2>
          <p>{t("format")}</p>
          <p className="pr-note">{t("privacy")}</p>
          {!member ? (
            <Link className="c-btn c-btn--action" href="/login?next=/assistant/language">
              {t("login")}
            </Link>
          ) : !verified ? (
            <p>{t("verify")}</p>
          ) : (
            <>
              <label className="pr-consent">
                <input type="checkbox" checked={consent} onChange={(e) => agree(e.target.checked)} />
                {t("consent")}
              </label>
              <button
                className="c-btn c-btn--action"
                disabled={!consent || busy}
                onClick={() => request("", { scenario: scene, lang: locale, consent })}
              >
                {t("start")}
              </button>
            </>
          )}
        </section>
      </div>
      {error && (
        <div role="alert">
          {error}{" "}
          <button
            className="text-link"
            onClick={() => {
              warn("");
              refresh(revision + 1);
            }}
          >
            {t("reload")}
          </button>
        </div>
      )}
      {member && history.length > 0 && (
        <section className="pr-history">
          <h2>{t("history")}</h2>
          {history.map((item) => (
            <div key={item.id} className="pr-row">
              <button className="text-link" disabled={busy} onClick={() => request(item.id)}>
                {t(`scenes.${item.scenario}`)} · {item.count}/6
              </button>
              <time dateTime={item.created_at}>
                {new Date(item.created_at).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" })}
              </time>
              {confirm === item.id ? (
                <>
                  <button className="text-link" disabled={busy} onClick={() => request(item.id, undefined, true)}>
                    {t("confirm")}
                  </button>
                  <button className="text-link" onClick={() => remove("")}>
                    {t("cancel")}
                  </button>
                </>
              ) : (
                <button className="text-link" onClick={() => remove(item.id)}>
                  {t("delete")}
                </button>
              )}
            </div>
          ))}
        </section>
      )}
    </>
  );
}

function Conversation({
  session,
  busy,
  error,
  leave,
  send,
}: {
  session: Session;
  busy: boolean;
  error: string;
  leave: () => void;
  send: (text: string) => Promise<boolean | undefined>;
}) {
  const t = useTranslations("practice");
  const [draft, setDraft] = useState("");
  const [voice, enable] = useState(false);
  const [listening, listen] = useState(false);
  const [notice, notify] = useState("");
  const [checking, check] = useState(false);
  const alive = useRef(false);
  const stop = useRef<() => void>(undefined);
  const log = useRef<HTMLDivElement>(null);
  const last = session.turns.at(-1);
  const done = session.count === 6;
  useEffect(() => {
    alive.current = true;
    enable(supportsLocalRecognition());
    return () => {
      alive.current = false;
      stop.current?.();
      window.speechSynthesis?.cancel();
    };
  }, []);
  useEffect(() => {
    if (log.current) {
      log.current.scrollTop = log.current.scrollHeight;
      if (session.count === 0) log.current.closest(".pr-grid")?.scrollIntoView({ block: "nearest" });
    }
  }, [session.count]);

  async function mic() {
    if (listening) {
      stop.current?.();
      listen(false);
      return;
    }
    check(true);
    const ready = await canRecognize();
    if (!alive.current) return;
    check(false);
    if (!ready) {
      enable(false);
      return;
    }
    window.speechSynthesis?.cancel();
    const fail = () => {
      listen(false);
      notify(t("micError"));
    };
    notify("");
    listen(true);
    try {
      stop.current = recognize((text) => {
        setDraft((old) => (old + " " + text).trim().slice(0, 600));
        listen(false);
      }, fail);
    } catch {
      fail();
    }
  }
  function line(text: string) {
    return (
      <div className="pr-speech">
        <p lang="en">{text}</p>
        <button className="text-link" disabled={listening} onClick={() => speak(text, () => notify(t("voiceError")))}>
          {t("hear")}
        </button>
      </div>
    );
  }
  return (
    <div className="pr-grid">
      <section className="pr-sheet">
        <div className="pr-bar">
          <h2>
            {t(`scenes.${session.scenario}`)} · {session.count}/6
          </h2>
          <button disabled={busy} className="text-link" onClick={leave}>
            {t("back")}
          </button>
        </div>
        <div ref={log} className="pr-log" role="log" tabIndex={0} aria-label={t("dialogue")}>
          {line(session.opening)}
          {session.turns.map((item, i) => (
            <div key={i}>
              <p className="pr-learner" lang="en">
                {item.text}
              </p>
              {line(item.reply)}
              {i < session.count - 1 && (
                <details>
                  <summary>
                    {t("feedback")} · {i + 1}
                  </summary>
                  <Feedback turn={item} />
                </details>
              )}
            </div>
          ))}
        </div>
        {!done && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (draft.trim() && !checking && !listening && (await send(draft.trim()))) setDraft("");
            }}
          >
            <label htmlFor="pr-input">{voice ? t("answer") : t("type")}</label>
            <textarea
              id="pr-input"
              value={draft}
              disabled={busy}
              lang="en"
              maxLength={600}
              rows={3}
              onChange={(e) => setDraft(e.target.value)}
            />
            <div className="pr-bar">
              {voice && (
                <button
                  type="button"
                  className="c-btn"
                  disabled={busy || checking}
                  aria-pressed={listening}
                  onClick={mic}
                >
                  {checking ? t("loading") : listening ? t("listening") : t("mic")}
                </button>
              )}
              <button className="c-btn c-btn--action" disabled={busy || checking || listening || !draft.trim()}>
                {busy ? t("sending") : t("send")}
              </button>
            </div>
          </form>
        )}
        {notice && <p role="status">{notice}</p>}
        {error && <p role="alert">{error}</p>}
      </section>
      <section className="pr-side" aria-live="polite">
        {done && last && (
          <>
            <h2>{t("summary")}</h2>
            <h3>{t("recurring")}</h3>
            {last.recurring.length ? last.recurring.map((v, i) => <p key={i}>{v}</p>) : <p>{t("none")}</p>}
            <h3>{t("remember")}</h3>
            {(last.remember.length
              ? last.remember
              : session.turns.flatMap((r) => r.better.map((b) => b.natural)).slice(-3)
            ).map((v, i) => (
              <p key={i} lang="en">
                {v}
              </p>
            ))}
          </>
        )}
        <h2>{t("feedback")}</h2>
        {last ? <Feedback turn={last} /> : <p>{t(`goals.${session.scenario}`)}</p>}
      </section>
    </div>
  );
}

function Feedback({ turn }: { turn: Turn }) {
  const t = useTranslations("practice");
  return (
    <>
      {turn.sample && <p>{t("sample")}</p>}
      {turn.corrections.map((c, i) => (
        <div key={i} className="pr-fix">
          <p lang="en">
            <del>{c.original}</del> → <strong>{c.corrected}</strong>
          </p>
          <p>{c.explanation}</p>
        </div>
      ))}
      {!turn.sample && !turn.corrections.length && <p>{t("clear")}</p>}
      {turn.better.map((b, i) => (
        <div key={i} className="pr-fix">
          <h3>{t("natural")}</h3>
          <p lang="en">
            <strong>{b.natural}</strong>
          </p>
          <p>{b.note}</p>
        </div>
      ))}
      {turn.cefr_estimate !== "unknown" && <p className="pr-note">{t("level", { level: turn.cefr_estimate })}</p>}
    </>
  );
}
