"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";

/**
 * An animated product frame that walks through one résumé review, stage by stage, in step with the
 * real pipeline (agent_runtime/career/pipeline.py STAGES): read the résumé with contact details
 * replaced, analyse the posting, match requirements, judge fit, four reviewers in parallel plus two
 * code checks, the chair's revision plan, then TAILOR_STAGES: the rewrite with its fact check, the
 * member's decisions, and the exported files. Everything shown is interface, not results: no names,
 * no outcome numbers, no testimonials.
 *
 * Timing lives in PHASES; every element says from which phase it shows (on(n)). The loop pauses
 * off-screen and on the pause button (WCAG 2.2.2); with reduced motion it rests on the final frame.
 * The animated frame is aria-hidden; screen readers get the same steps as a list.
 */

// How long each phase lasts, in ms. About 26 s per loop.
const PHASES = [
  900, 1000, 1500, // upload
  1400, 1700, 1500, // match
  1200, 700, 700, 800, 1300, // panel
  900, 1400, 1300, 1700, // plan
  1500, 2000, 1400, // rewrite
  1100, 2400, // export
  700, // fade
] as const;
const FINAL = PHASES.length - 2; // the "résumé ready" frame

type Pane = "upload" | "match" | "panel" | "plan" | "rewrite" | "export";
const paneOf = (p: number): Pane =>
  p < 3 ? "upload" : p < 6 ? "match" : p < 11 ? "panel" : p < 15 ? "plan" : p < 18 ? "rewrite" : "export";

const REQS = [
  { key: "sql", bucket: "has" },
  { key: "bi", bucket: "has" },
  { key: "python", bucket: "partial" },
  { key: "report", bucket: "has" },
  { key: "retail", bucket: "gap" },
] as const;
const REVIEWERS = [
  { key: "recruiter", at: 7, interview: "yes" },
  { key: "manager", at: 8, interview: "maybe" },
  { key: "coach", at: 9, interview: "yes" },
  { key: "peer", at: 10, interview: "maybe" },
] as const;
const PLAN = [
  { key: "rewrite", at: 11 },
  { key: "detail", at: 12 },
  { key: "reorder", at: 13 },
] as const;
// Sidebar stages and the phases in which each becomes active and done
const STAGES = [
  { key: "read", at: 2, done: 3 },
  { key: "job", at: 3, done: 4 },
  { key: "match", at: 4, done: 5 },
  { key: "fit", at: 5, done: 6 },
  { key: "panel", at: 6, done: 11 },
  { key: "plan", at: 11, done: 14 },
  { key: "rewrite", at: 15, done: 18 },
  { key: "export", at: 18, done: 19 },
] as const;
const NOTES = [
  { key: "redact", from: 2, to: 5, side: "left" },
  { key: "parallel", from: 6, to: 10, side: "right" },
  { key: "invent", from: 12, to: 14, side: "left" },
  { key: "guard", from: 16, to: 17, side: "right" },
] as const;
// What the title bar says from which phase on
const STATUS = [
  { from: 19, key: "exported", done: true },
  { from: 15, key: "rewriting", done: false },
  { from: 14, key: "ready", done: true },
  { from: 0, key: "running", done: false },
] as const;

const delay = (ms: number): CSSProperties => ({ ["--d" as string]: `${ms}ms` });

export function ReviewDemo({ className = "" }: { className?: string }) {
  const t = useTranslations("reviewDemo");
  const root = useRef<HTMLElement>(null);
  const [phase, setPhase] = useState<number>(FINAL);
  const [playing, setPlaying] = useState(false);
  const [visible, setVisible] = useState(false);
  const [userPaused, setUserPaused] = useState(false);

  // Start from the beginning once motion is allowed; reduced motion keeps the final frame.
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (!reduce.matches) {
      setPhase(0);
      setPlaying(true);
    }
  }, []);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const io = new IntersectionObserver((entries) => setVisible(entries.some((e) => e.isIntersecting)), {
      threshold: 0.25,
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const running = playing && visible && !userPaused;
  useEffect(() => {
    if (!running) return;
    const id = window.setTimeout(() => setPhase((p) => (p + 1) % PHASES.length), PHASES[phase]);
    return () => window.clearTimeout(id);
  }, [running, phase]);

  const toggle = useCallback(() => {
    if (!playing) {
      setPlaying(true);
      setUserPaused(false);
      if (phase >= FINAL) setPhase(0);
      return;
    }
    setUserPaused((v) => !v);
  }, [playing, phase]);

  const on = (n: number) => phase >= n && phase < PHASES.length - 1;
  const pane = paneOf(phase);
  const fading = phase === PHASES.length - 1;
  const paused = !running;
  const status = STATUS.find((s) => phase >= s.from)!;

  return (
    <figure ref={root} className={`rdemo ${className}`} data-fading={fading || undefined}>
      <div className="rdemo__stage" aria-hidden="true">
        <div className="rdemo__window">
          <div className="rdemo__bar">
            <span className="rdemo__dots"><i /><i /><i /></span>
            <span className="rdemo__app">{t("app")}</span>
            <span className="rdemo__timer" data-on={on(2) || undefined}>
              <span className="rdemo__spin" data-done={status.done || undefined} />
              {t(status.key)}
            </span>
          </div>
          <div className="rdemo__body">
            <ol className="rdemo__stages">
              {STAGES.map((s) => (
                <li key={s.key} data-state={on(s.done) ? "done" : on(s.at) ? "active" : "todo"}>
                  <span className="rdemo__tick" />
                  {t(`stages.${s.key}`)}
                </li>
              ))}
            </ol>

            <div className="rdemo__main">
              {/* 1. Upload: the file and the posting arrive; the header lines become placeholders */}
              <section className="rdemo__pane" data-show={pane === "upload" || undefined}>
                <div className="rdemo__files">
                  <div className="rdemo__file" data-on={on(0) || undefined}>
                    <span className="rdemo__doc" />
                    <span>
                      <b translate="no">resume.pdf</b>
                      <small>{t("upload.size")}</small>
                    </span>
                  </div>
                  <div className="rdemo__file rdemo__file--job" data-on={on(1) || undefined}>
                    <span className="rdemo__doc rdemo__doc--job" />
                    <span>
                      <b>{t("upload.job")}</b>
                      <small>{t("upload.jobMeta")}</small>
                    </span>
                  </div>
                </div>
                <div className="rdemo__page">
                  <div className="rdemo__header">
                    {(["[NAME]", "[PHONE]", "[EMAIL]"] as const).map((p, i) => (
                      <span key={p} className="rdemo__pii" data-on={on(2) || undefined} style={delay(i * 180)}>
                        <span className="rdemo__pii-raw" />
                        <code translate="no">{p}</code>
                      </span>
                    ))}
                  </div>
                  <span className="rdemo__line" style={{ width: "92%" }} />
                  <span className="rdemo__line" style={{ width: "78%" }} />
                  <span className="rdemo__line" style={{ width: "86%" }} />
                  <span className="rdemo__line rdemo__line--h" style={{ width: "34%" }} />
                  <span className="rdemo__line" style={{ width: "88%" }} />
                  <span className="rdemo__line" style={{ width: "64%" }} />
                </div>
              </section>

              {/* 2. Requirements quoted from the posting, each matched against the résumé */}
              <section className="rdemo__pane" data-show={pane === "match" || undefined}>
                <p className="rdemo__head">
                  {t("match.title")} <span className="rdemo__muted">· {t("match.quoted")}</span>
                </p>
                <ul className="rdemo__reqs">
                  {REQS.map((r, i) => (
                    <li key={r.key} data-on={on(3) || undefined} style={delay(i * 120)}>
                      <q>{t(`match.reqs.${r.key}`)}</q>
                      <span className="rdemo__bucket" data-bucket={r.bucket} data-on={on(4) || undefined} style={delay(i * 200)}>
                        {t(`match.buckets.${r.bucket}`)}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="rdemo__verdict" data-on={on(5) || undefined}>
                  <span className="rdemo__verdict-dot" />
                  {t("match.verdict")}
                </p>
              </section>

              {/* 3. Four reviewers score in parallel; two code checks run beside them */}
              <section className="rdemo__pane" data-show={pane === "panel" || undefined}>
                <ul className="rdemo__seats">
                  {REVIEWERS.map((r, i) => (
                    <li key={r.key} data-on={on(6) || undefined} data-done={on(r.at) || undefined} style={delay(i * 90)}>
                      <span className="rdemo__seat-head">
                        <span className="rdemo__ring" />
                        <b>{t(`panel.${r.key}.role`)}</b>
                      </span>
                      <span className="rdemo__seat-body">
                        <span className="rdemo__interview" data-v={r.interview}>
                          {t("panel.interview")} {t(`panel.${r.interview}`)}
                        </span>
                        <span>{t(`panel.${r.key}.note`)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="rdemo__checks">
                  <span data-on={on(9) || undefined}>
                    <span className="rdemo__square" />
                    {t("panel.ats")}
                    <b className="rdemo__meter"><i style={{ width: "78%" }} /></b>
                    <b>78%</b>
                  </span>
                  <span data-on={on(10) || undefined}>
                    <span className="rdemo__square" />
                    {t("panel.writing")}
                  </span>
                </div>
              </section>

              {/* 4. The chair combines everything into a revision plan */}
              <section className="rdemo__pane" data-show={pane === "plan" || undefined}>
                <p className="rdemo__head">{t("plan.title")}</p>
                <ol className="rdemo__plan">
                  {PLAN.map((p) => (
                    <li key={p.key} data-on={on(p.at) || undefined}>
                      <span className="rdemo__action" data-action={p.key}>{t(`plan.${p.key}.action`)}</span>
                      <span>{t(`plan.${p.key}.text`)}</span>
                    </li>
                  ))}
                </ol>
                <p className="rdemo__done" data-on={on(14) || undefined}>
                  <span className="rdemo__check" />
                  {t("done")}
                </p>
              </section>

              {/* 5. Rewritten lines: one the member accepts, one the fact check turns down */}
              <section className="rdemo__pane" data-show={pane === "rewrite" || undefined}>
                <p className="rdemo__head">{t("rewrite.title")}</p>
                <ul className="rdemo__edits">
                  <li data-on={on(15) || undefined}>
                    <span className="rdemo__before">{t("rewrite.accepted.before")}</span>
                    <span className="rdemo__after">{t("rewrite.accepted.after")}</span>
                    <span className="rdemo__bucket" data-bucket="has" data-on={on(17) || undefined}>{t("rewrite.accepted.state")}</span>
                  </li>
                  <li data-on={on(15) || undefined} style={delay(220)}>
                    <span className="rdemo__before">{t("rewrite.refused.before")}</span>
                    <span className="rdemo__after" data-refused={on(16) || undefined}>{t("rewrite.refused.after")}</span>
                    <span className="rdemo__bucket" data-bucket="gap" data-on={on(16) || undefined}>{t("rewrite.refused.state")}</span>
                  </li>
                </ul>
              </section>

              {/* 6. The files, read back the way a hiring system reads them */}
              <section className="rdemo__pane" data-show={pane === "export" || undefined}>
                <div className="rdemo__files">
                  {(["Resume.pdf", "Resume.docx"] as const).map((name, i) => (
                    <div key={name} className="rdemo__file" data-on={on(18) || undefined} style={delay(i * 160)}>
                      <span className={`rdemo__doc${i ? " rdemo__doc--job" : ""}`} />
                      <b translate="no">{name}</b>
                    </div>
                  ))}
                </div>
                <div className="rdemo__page">
                  {[34, 92, 86, 78, 30, 88, 70].map((w, i) => (
                    <span key={i} className={`rdemo__line${i % 4 ? "" : " rdemo__line--h"}`} style={{ width: `${w}%` }} />
                  ))}
                </div>
                <p className="rdemo__done" data-on={on(19) || undefined}>
                  <span className="rdemo__check" />
                  {t("readback")}
                </p>
              </section>
            </div>
          </div>
        </div>

        {NOTES.map((n) => (
          <p key={n.key} className={`rdemo__note rdemo__note--${n.side}`} data-on={(phase >= n.from && phase <= n.to) || undefined}>
            {t(`notes.${n.key}`)}
          </p>
        ))}
      </div>

      <figcaption className="u-visually-hidden">
        {t("summary.title")}
        <ol>
          {(["one", "two", "three", "four", "five", "six", "seven"] as const).map((k) => (
            <li key={k}>{t(`summary.${k}`)}</li>
          ))}
        </ol>
      </figcaption>

      <button type="button" className="rdemo__toggle" onClick={toggle}>
        <span className={paused ? "rdemo__icon-play" : "rdemo__icon-pause"} aria-hidden="true" />
        <span className="u-visually-hidden">{paused ? t("play") : t("pause")}</span>
      </button>
    </figure>
  );
}
