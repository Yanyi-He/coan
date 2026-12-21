"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useMemo, useState } from "react";

import { api } from "@/lib/api";
import { type Change, type ChangeDecision, type DecisionAction, type ReviewDetail, entryOf } from "@/lib/career";
import { diffWords, sideOf } from "@/lib/diff";
import { ApiError } from "@/lib/errors";

const ACTIONS = ["accept", "reject", "edit"] as const;
type Choice = { action: DecisionAction; text: string };

function Line({ change, side }: { change: Change; side: "before" | "after" }) {
  const Mark = side === "before" ? "del" : "ins";
  return sideOf(diffWords(change.original, change.revised), side).map((part, i) =>
    part.kind === "same" ? <span key={i}>{part.text}</span> : <Mark key={i}>{part.text}</Mark>,
  );
}

/** Every change on its own: accept it, keep the original, or write it yourself. Nothing is applied unasked. */
export function TailorDecide({ review, onSaved }: { review: ReviewDetail; onSaved: (review: ReviewDetail) => void }) {
  const t = useTranslations("assistant.career.tailor.decide");
  const te = useTranslations("errors");
  const tailored = review.result.tailored!;
  const final = review.result.final;
  const bullets = review.result.resume?.bullets ?? {};
  const [choices, setChoices] = useState<Record<string, Choice>>(() =>
    Object.fromEntries((final?.decisions.changes ?? []).map((d) => [d.change_id, { action: d.action, text: d.text ?? "" }])),
  );
  const [restored, setRestored] = useState<string[]>(final?.decisions.restored ?? []);
  const [name, setName] = useState(review.tailoring.header?.name ?? "");
  const [lines, setLines] = useState((review.tailoring.header?.lines ?? []).join("\n"));
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  // Changes under the job they belong to, in résumé order
  const groups = useMemo(() => {
    const order = Object.keys(tailored.entries);
    const byEntry = new Map<string, Change[]>();
    for (const change of tailored.changes) {
      const entry = entryOf(change.path);
      byEntry.set(entry, [...(byEntry.get(entry) ?? []), change]);
    }
    return [...byEntry.entries()].sort(([a], [b]) => order.indexOf(a) - order.indexOf(b));
  }, [tailored]);
  const titles = new Map(tailored.title_changes.map((c) => [c.path, c]));
  const decided = tailored.changes.filter((c) => choices[c.id]).length;

  const choose = (change: Change, action: DecisionAction) =>
    setChoices((all) => ({
      ...all,
      [change.id]: { action, text: action === "edit" ? all[change.id]?.text || change.revised : (all[change.id]?.text ?? "") },
    }));

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailure(null);
    const changes: ChangeDecision[] = tailored.changes.flatMap((c) => {
      const choice = choices[c.id];
      if (!choice) return [];
      // An edit left empty means: take the line back
      if (choice.action === "edit" && !choice.text.trim()) return [{ change_id: c.id, action: "reject" as const }];
      return [{ change_id: c.id, action: choice.action, ...(choice.action === "edit" ? { text: choice.text.trim() } : {}) }];
    });
    try {
      onSaved(
        await api<ReviewDetail>(`/career/reviews/${review.id}/decisions`, {
          method: "POST",
          json: {
            changes,
            restored,
            header: { name: name.trim(), lines: lines.split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 6) },
          },
        }),
      );
    } catch (err) {
      setFailure(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="cr-tailor" onSubmit={save}>
      <div className="cr-tailor__main">
        <section aria-labelledby="cr-changes-h">
          <div className="cr-tailor__bar">
            <h2 id="cr-changes-h" className="cr-h2">{t("title")}</h2>
            {tailored.changes.length ? (
              <>
                <p className="cr-hint" role="status">{t("count", { decided, total: tailored.changes.length })}</p>
                <button
                  type="button"
                  className="c-btn c-btn--secondary c-btn--sm"
                  onClick={() => setChoices(Object.fromEntries(tailored.changes.map((c) => [c.id, { action: "accept" as const, text: choices[c.id]?.text ?? "" }])))}
                >
                  {t("acceptAll")}
                </button>
              </>
            ) : null}
          </div>
          {!tailored.changes.length ? <p>{t("none")}</p> : null}
          {groups.map(([entry, changes]) => (
            <div key={entry} className="cr-group">
              {tailored.entries[entry] ? <h3 className="cr-group__title" lang="en">{tailored.entries[entry]}</h3> : null}
              {changes.map((change) => {
                const choice = choices[change.id];
                const title = titles.get(change.path);
                const warnings = choice?.action === "edit" ? (final?.warnings ?? []).filter((w) => w.change_id === change.id) : [];
                return (
                  <article key={change.id} className="cr-change" data-choice={choice?.action}>
                    <dl className="cr-diff">
                      <dt>{t("before")}</dt>
                      <dd className="cr-diff__before" lang="en"><Line change={change} side="before" /></dd>
                      <dt>{t("after")}</dt>
                      <dd className="cr-diff__after" lang="en"><Line change={change} side="after" /></dd>
                    </dl>
                    <p className="cr-change__why">{change.source === "code" ? t("addedByCode") : change.reason}</p>
                    {change.source === "model" && change.keywords.length ? <p className="cr-change__why">{t("adds", { skills: change.keywords.join(", ") })}</p> : null}
                    {title ? <p className="c-notice c-notice--warning">{t("titleChange", { revised: title.revised, original: title.original })}</p> : null}
                    <div className="c-options" role="radiogroup" aria-label={change.revised}>
                      {ACTIONS.map((action) => (
                        <label key={action} className="c-option">
                          <input type="radio" name={`choice-${change.id}`} checked={choice?.action === action} onChange={() => choose(change, action)} />
                          <span>{t(action)}</span>
                        </label>
                      ))}
                    </div>
                    {choice?.action === "edit" ? (
                      <textarea
                        className="c-textarea cr-change__edit"
                        aria-label={t("yourWording")}
                        rows={3}
                        maxLength={400}
                        value={choice.text}
                        onChange={(e) => setChoices((all) => ({ ...all, [change.id]: { action: "edit", text: e.target.value } }))}
                      />
                    ) : null}
                    {warnings.map((w) => (
                      <p key={`${w.kind}-${w.detail}`} className="c-notice c-notice--warning">
                        {w.kind === "protected" ? t("warnLink") : t("warn", { detail: w.detail })}
                      </p>
                    ))}
                  </article>
                );
              })}
            </div>
          ))}
          {tailored.unplaced_keywords.length ? <p className="cr-hint">{t("unplaced", { skills: tailored.unplaced_keywords.join(", ") })}</p> : null}
        </section>

        {tailored.hidden.length ? (
          <section aria-labelledby="cr-hidden-h">
            <h2 id="cr-hidden-h" className="cr-h3">{t("hidden")}</h2>
            <ul className="cr-hidden">
              {tailored.hidden.map((path) => (
                <li key={path}>
                  <label className="c-check">
                    <input
                      type="checkbox"
                      checked={restored.includes(path)}
                      onChange={(e) => setRestored((all) => (e.target.checked ? [...all, path] : all.filter((p) => p !== path)))}
                    />
                    <span><span className="u-visually-hidden">{t("restore")} </span><span lang="en">{bullets[path]}</span></span>
                  </label>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {tailored.questions.length ? (
          <section aria-labelledby="cr-more-h">
            <h2 id="cr-more-h" className="cr-h3">{t("questions")}</h2>
            <ul className="cr-questions">
              {tailored.questions.map((q) => (
                <li key={q.id}>{q.question}<span className="cr-questions__about" lang="en">{bullets[q.target]}</span></li>
              ))}
            </ul>
          </section>
        ) : null}

        {tailored.dropped.length ? (
          <details className="cr-more">
            <summary>{t("dropped", { count: tailored.dropped.length })}</summary>
            <ul className="cr-dropped">
              {tailored.dropped.map((d) => (
                <li key={`${d.path}-${d.revised}`}>
                  <span lang="en">{d.revised}</span>
                  <span className="cr-hint">{t(`kinds.${d.kind}`)}{d.detail && d.kind.startsWith("new_") ? <>: <span lang="en">{d.detail}</span></> : null}</span>
                </li>
              ))}
            </ul>
          </details>
        ) : null}

        <section aria-labelledby="cr-header-h">
          <h2 id="cr-header-h" className="cr-h3">{t("header")}</h2>
          <div className="cr-field">
            <label className="c-label" htmlFor="cr-name">{t("name")}</label>
            <input id="cr-name" className="c-input" maxLength={120} value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="cr-field">
            <label className="c-label" htmlFor="cr-lines">{t("lines")}</label>
            <textarea id="cr-lines" className="c-textarea cr-lines" rows={3} value={lines} onChange={(e) => setLines(e.target.value)} />
            <p className="cr-hint">{t("headerNote")}</p>
          </div>
        </section>

        {failure ? <p className="c-notice c-notice--error" role="alert">{failure}</p> : null}
        {final?.warnings.length && !busy ? <p className="c-notice c-notice--warning" role="status">{t("checkNotes")}</p> : null}
        <div className="cr-actions">
          <button type="submit" className="c-btn c-btn--action c-btn--lg" disabled={busy}>{busy ? t("saving") : t("save")}</button>
          {decided < tailored.changes.length ? <p className="cr-hint">{t("undecided")}</p> : null}
        </div>
      </div>
      <TailorReaders review={review} />
    </form>
  );
}

/** Beside the changes: how the two final readers saw the version, and what they would ask about. */
function TailorReaders({ review }: { review: ReviewDetail }) {
  const t = useTranslations("assistant.career.tailor.decide");
  const tr = useTranslations("assistant.career.report");
  const tailored = review.result.tailored!;
  const percent = (v: number) => `${Math.round(v * 100)}%`;
  return (
    <aside className="cr-tailor__aside" aria-labelledby="cr-readers-h">
      <h2 id="cr-readers-h" className="cr-h3">{t("readers")}</h2>
      {tailored.audits.map((audit) => (
        <article key={audit.role} className="cr-reader">
          <h3>{tr(`roles.${audit.role}`)}</h3>
          <p className={`cr-reader__verdict cr-reader__verdict--${audit.verdict}`}>{t(`verdicts.${audit.verdict}`)}</p>
          <p>{audit.summary}</p>
          {audit.would_probe.length ? (
            <>
              <h4>{t("probe")}</h4>
              <ul>{audit.would_probe.map((q) => <li key={q}>{q}</li>)}</ul>
            </>
          ) : null}
        </article>
      ))}
      <dl className="cr-facts">
        <div><dt>{tr("atsScore")}</dt><dd>{t("fromTo", { from: percent(tailored.ats_before), to: percent(tailored.ats_after) })}</dd></div>
      </dl>
    </aside>
  );
}
