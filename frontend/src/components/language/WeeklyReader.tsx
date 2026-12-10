"use client";

import { useLocale, useTranslations } from "next-intl";
import { type KeyboardEvent, Fragment, useId, useMemo, useRef, useState } from "react";

import type { IdiomItem, Sentence, VocabularyItem, WeeklyDetail } from "@/lib/language";
import { MarkEnglish } from "./MarkEnglish";

type View = "en" | "zh" | "both";
type TabKey = "long" | "vocab" | "idioms" | "ielts" | "discussion" | "quiz";
type Note = { kind: "vocab"; item: VocabularyItem } | { kind: "idiom"; item: IdiomItem };

const TABS: TabKey[] = ["long", "vocab", "idioms", "ielts", "discussion", "quiz"];

/** Where each note's words sit in its sentence (first match, case-insensitive). */
function findMarks(sentence: Sentence, vocab: VocabularyItem[], idioms: IdiomItem[]) {
  const text = sentence.en.toLowerCase();
  const marks: { start: number; end: number; note: Note }[] = [];
  const place = (needles: string[], note: Note) => {
    for (const needle of needles) {
      if (!needle) continue;
      const re = new RegExp(`\\b${needle.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`, "i");
      const m = re.exec(text);
      if (m) {
        const end = m.index + (/^[a-z'-]+$/i.test(needle) ? (text.slice(m.index).match(/^[a-z'-]+/i)?.[0].length ?? needle.length) : needle.length);
        if (!marks.some((x) => m.index < x.end && end > x.start)) marks.push({ start: m.index, end, note });
        return;
      }
    }
  };
  idioms.filter((i) => i.sentence_id === sentence.id).forEach((item) => place([item.phrase], { kind: "idiom", item }));
  vocab.filter((v) => v.sentence_id === sentence.id).forEach((item) => place([item.word, item.lemma], { kind: "vocab", item }));
  return marks.sort((a, b) => a.start - b.start);
}

function Marked({ sentence, vocab, idioms, onNote }: {
  sentence: Sentence; vocab: VocabularyItem[]; idioms: IdiomItem[]; onNote: (n: Note) => void;
}) {
  const marks = findMarks(sentence, vocab, idioms);
  const out: React.ReactNode[] = [];
  let cursor = 0;
  marks.forEach((m, i) => {
    out.push(sentence.en.slice(cursor, m.start));
    out.push(
      <mark key={i} className={`rd__mark rd__mark--${m.note.kind}`}
        onClick={(e) => { e.stopPropagation(); onNote(m.note); }}>
        {sentence.en.slice(m.start, m.end)}
      </mark>,
    );
    cursor = m.end;
  });
  out.push(sentence.en.slice(cursor));
  return <>{out}</>;
}

/**
 * The weekly reader. Select a sentence (click, or Tab and Enter) to see the notes that belong to it;
 * vocabulary and idioms are underlined in the text. Study notes sit in tabs beside the article. Quiz
 * answers stay in the browser.
 *
 * The article is English learning material in both interfaces. The Chinese site adds Chinese
 * translations and explanations (English, Chinese or both side by side); the English site explains
 * in English only and shows no Chinese at all.
 */
export function WeeklyReader({ detail }: { detail: WeeklyDetail }) {
  const t = useTranslations("language.reader");
  const zhUI = useLocale() === "zh";
  const p = detail.payload;
  const [view, setView] = useState<View>("en");
  const [selected, setSelected] = useState<string | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [tab, setTab] = useState<TabKey>("long");
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const base = useId();

  const longIds = useMemo(() => new Set(p.long_sentences.map((l) => l.sentence_id)), [p.long_sentences]);
  const sentences = useMemo(() => new Map(p.paragraphs.flatMap((para) => para.sentences.map((s) => [s.id, s] as const))), [p.paragraphs]);
  const notesFor = (id: string): Note[] => [
    ...p.vocabulary.filter((v) => v.sentence_id === id).map((item) => ({ kind: "vocab" as const, item })),
    ...p.idioms.filter((i) => i.sentence_id === id).map((item) => ({ kind: "idiom" as const, item })),
  ];

  const choose = (id: string) => {
    setSelected((cur) => (cur === id ? null : id));
    setNote(null);
  };
  const onSentenceKey = (e: KeyboardEvent<HTMLSpanElement>, id: string) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      choose(id);
    }
  };
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const next = e.key === "ArrowRight" ? (i + 1) % TABS.length : e.key === "ArrowLeft" ? (i - 1 + TABS.length) % TABS.length : null;
    if (next === null) return;
    e.preventDefault();
    setTab(TABS[next]!);
    tabRefs.current[next]?.focus();
  };

  const sentenceEl = (s: Sentence, lang: "en" | "zh") => (
    <span
      key={`${s.id}-${lang}`}
      className={`rd__s${selected === s.id ? " is-selected" : ""}`}
      role="button"
      tabIndex={lang === "en" || view === "zh" ? 0 : -1}
      aria-pressed={selected === s.id}
      onClick={() => choose(s.id)}
      onKeyDown={(e) => onSentenceKey(e, s.id)}
      lang={lang === "en" ? "en" : "zh-CN"}
    >
      {lang === "en" && longIds.has(s.id) ? <span className="rd__long" role="img" aria-label={t("longMark")} lang={zhUI ? "zh-CN" : undefined}>◆</span> : null}
      {lang === "en" ? <Marked sentence={s} vocab={p.vocabulary} idioms={p.idioms} onNote={setNote} /> : s.zh}
      {zhUI && lang === "en" && view === "en" && selected === s.id ? <span className="rd__tr" lang="zh-CN">{s.zh}</span> : null}{" "}
    </span>
  );

  const quizScore = Object.entries(answers).filter(([i, a]) => p.quiz[Number(i)]?.answer_index === a).length;

  const noteCard = (n: Note) => (
    <div className="rd__note">
      {n.kind === "vocab" ? (
        <>
          <h3 lang="en">{n.item.word} <span className="rd__ipa">{n.item.ipa}</span></h3>
          <p className="rd__tags"><span>{n.item.pos}</span><span>{n.item.cefr}</span></p>
          {zhUI ? <p><MarkEnglish text={n.item.meaning_zh} /></p> : null}
          <p lang="en">{n.item.meaning_en}</p>
          {n.item.collocations.length ? <p><b>{t("collocations")}:</b> <span lang="en">{n.item.collocations.join(" · ")}</span></p> : null}
          <p><b>{t("example")}:</b> <span lang="en">{n.item.example.en}</span>{zhUI ? <><br /><MarkEnglish text={n.item.example.zh} /></> : null}</p>
        </>
      ) : (
        <>
          <h3 lang="en">{n.item.phrase}</h3>
          {zhUI ? <p><MarkEnglish text={n.item.meaning_zh} /></p> : null}
          <p lang="en">{n.item.meaning_en}</p>
          {zhUI && n.item.note_zh ? <p><MarkEnglish text={n.item.note_zh} /></p> : null}
        </>
      )}
    </div>
  );

  if (detail.mode === "guided") {
    return (
      <div className="rd rd--guided">
        <p className="rd__lede">{t("guidedNote")}</p>
        <a className="c-btn c-btn--action" href={p.meta.url} target="_blank" rel="noopener noreferrer">{t("original")}</a>
        {p.background ? (
          <section className="rd__block"><h2 className="t-h3">{t("background")}</h2><p lang="en">{p.background.en}</p>{zhUI ? <p><MarkEnglish text={p.background.zh} /></p> : null}</section>
        ) : null}
        <section className="rd__block"><h2 className="t-h3">{t("preReading")}</h2>
          <ul className="rd__list">{p.vocabulary.map((v) => <li key={v.word}>{noteCard({ kind: "vocab", item: v })}</li>)}</ul>
        </section>
        <section className="rd__block"><h2 className="t-h3">{t("watchFor")}</h2>
          <ul className="rd__list">{p.idioms.map((i) => <li key={i.phrase}>{noteCard({ kind: "idiom", item: i })}</li>)}</ul>
        </section>
      </div>
    );
  }

  return (
    <div className="rd">
      <div className="rd__progress" aria-hidden="true" />
      <div className="rd__toolbar">
        {zhUI ? (
          <div className="rd__views" role="radiogroup" aria-label={t("view")}>
            {(["en", "zh", "both"] as View[]).map((v) => (
              <button key={v} type="button" role="radio" aria-checked={view === v} className="rd__view" onClick={() => setView(v)}>
                {t(v === "en" ? "viewEn" : v === "zh" ? "viewZh" : "viewBoth")}
              </button>
            ))}
          </div>
        ) : <span />}
        <a className="text-link" href={p.meta.url} target="_blank" rel="noopener noreferrer">{t("original")}</a>
      </div>

      <div className="rd__layout">
        {/* The article is English learning material; Chinese sentences inside carry lang="zh-CN" */}
        <article className={`rd__article rd__article--${view}`} lang="en" aria-label={p.meta.title}>
          {p.summary.en ? (
            <section className="rd__summary"><h2 className="t-label">{t("summary")}</h2><p lang="en">{p.summary.en}</p>{zhUI ? <p><MarkEnglish text={p.summary.zh} /></p> : null}</section>
          ) : null}
          {p.paragraphs.map((para) =>
            view === "both" ? (
              <div key={para.id} className="rd__pair">
                <p>{para.sentences.map((s) => sentenceEl(s, "en"))}</p>
                <p>{para.sentences.map((s) => sentenceEl(s, "zh"))}</p>
              </div>
            ) : (
              <p key={para.id}>{para.sentences.map((s) => sentenceEl(s, view))}</p>
            ),
          )}
          {p.meta.attribution ? (
            <p className="rd__credit">
              {p.meta.attribution}{" "}
              {p.meta.license_url ? <a href={p.meta.license_url} target="_blank" rel="noopener noreferrer">{p.meta.license}</a> : p.meta.license}
            </p>
          ) : null}
        </article>

        <aside className="rd__aside glass glass--light" aria-label={t("panels")}>
          {note ? (
            <div className="rd__note-wrap">
              <button type="button" className="rd__close" onClick={() => setNote(null)}>{t("close")}</button>
              {noteCard(note)}
            </div>
          ) : selected && sentences.get(selected) ? (
            <div className="rd__note-wrap">
              <p className="rd__selected" lang="en">{sentences.get(selected)!.en}</p>
              {zhUI ? <p className="rd__selected-zh"><MarkEnglish text={sentences.get(selected)!.zh} /></p> : null}
              <ul className="rd__inline-notes">
                {notesFor(selected).map((n) => (
                  <li key={n.kind === "vocab" ? n.item.word : n.item.phrase}>
                    <button type="button" className="rd__chip" onClick={() => setNote(n)}>{n.kind === "vocab" ? n.item.word : n.item.phrase}</button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="rd__tabs" role="tablist" aria-label={t("panels")}>
            {TABS.map((key, i) => (
              <button key={key} ref={(el) => { tabRefs.current[i] = el; }} type="button" role="tab" id={`${base}-${key}`}
                aria-selected={tab === key} aria-controls={`${base}-panel`} tabIndex={tab === key ? 0 : -1}
                className="rd__tab" onClick={() => setTab(key)} onKeyDown={(e) => onTabKey(e, i)}>
                {t(`tabs.${key}`)}
              </button>
            ))}
          </div>
          <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-${tab}`} className="rd__panel">
            {tab === "long" ? (
              <ol className="rd__list">
                {p.long_sentences.map((ls) => (
                  <li key={ls.sentence_id}>
                    <p className="rd__chunks" lang="en">
                      {ls.chunks.map((c, i) => (
                        <Fragment key={i}><span className={`rd__chunk rd__chunk--${i % 4}`} title={zhUI ? c.zh : c.role}>{c.text}</span>{" "}</Fragment>
                      ))}
                    </p>
                    <ul className="rd__roles">{ls.chunks.map((c, i) => <li key={i}><span className={`rd__dot rd__chunk--${i % 4}`} />{zhUI ? <MarkEnglish text={c.zh} /> : c.role}</li>)}</ul>
                    {zhUI ? <p><MarkEnglish text={ls.explanation_zh} /></p> : ls.explanation_en ? <p>{ls.explanation_en}</p> : null}
                  </li>
                ))}
              </ol>
            ) : tab === "vocab" ? (
              <ul className="rd__list">{p.vocabulary.map((v) => <li key={v.word}><button type="button" className="rd__chip" onClick={() => setNote({ kind: "vocab", item: v })}>{v.word}</button> {zhUI ? <MarkEnglish text={v.meaning_zh} /> : <span lang="en">{v.meaning_en}</span>}</li>)}</ul>
            ) : tab === "idioms" ? (
              p.idioms.length ? (
                <ul className="rd__list">{p.idioms.map((i) => <li key={i.phrase}>{noteCard({ kind: "idiom", item: i })}</li>)}</ul>
              ) : <p>{t("noIdioms")}</p>
            ) : tab === "ielts" && p.ielts ? (
              <>
                <h3 className="rd__sub">{t("writing")}</h3>
                <ul className="rd__list">{p.ielts.writing.map((w) => <li key={w.expression}><b lang="en">{w.expression}</b> {zhUI ? null : <span className="rd__tags"><span>{w.function}</span></span>}<p lang="en">{w.example}</p>{zhUI ? <p><MarkEnglish text={w.zh} /></p> : null}</li>)}</ul>
                <h3 className="rd__sub">{t("speaking")}</h3>
                <ul className="rd__list">{p.ielts.speaking.map((s) => <li key={s.expression}><b lang="en">{s.expression}</b> {zhUI ? null : <span className="rd__tags"><span>{s.topic}</span></span>}<p lang="en">{s.example}</p>{zhUI ? <p><MarkEnglish text={s.zh} /></p> : null}</li>)}</ul>
              </>
            ) : tab === "discussion" ? (
              <ol className="rd__list">{p.discussion.map((d) => <li key={d.en}><p lang="en">{d.en}</p>{zhUI ? <p><MarkEnglish text={d.zh} /></p> : null}</li>)}</ol>
            ) : tab === "quiz" ? (
              <div className="rd__quiz">
                {p.quiz.map((q, qi) => {
                  const chosen = answers[qi];
                  return (
                    <fieldset key={qi} className="rd__q">
                      <legend lang="en">{qi + 1}. {q.question}</legend>
                      {q.options.map((o, oi) => (
                        <label key={oi} className={`choice${chosen !== undefined && oi === q.answer_index ? " is-right" : ""}`}>
                          <input type="radio" name={`${base}-q${qi}`} checked={chosen === oi} disabled={chosen !== undefined}
                            onChange={() => setAnswers((a) => ({ ...a, [qi]: oi }))} />
                          <span lang="en">{o}</span>
                        </label>
                      ))}
                      {chosen !== undefined ? (
                        <p className="rd__feedback" role="status">{chosen === q.answer_index ? t("correct") : t("wrong")} {zhUI ? <MarkEnglish text={q.explanation_zh} /> : (q.explanation_en ?? "")}</p>
                      ) : null}
                    </fieldset>
                  );
                })}
                {Object.keys(answers).length === p.quiz.length && p.quiz.length ? (
                  <p className="rd__score" role="status">{t("score", { n: quizScore, total: p.quiz.length })}</p>
                ) : null}
              </div>
            ) : null}
          </div>
        </aside>
      </div>
    </div>
  );
}
