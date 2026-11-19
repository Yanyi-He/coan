"use client";

import { useTranslations } from "next-intl";
import { type DragEvent, useEffect, useId, useRef, useState } from "react";

import { RESUME_ACCEPT, RESUME_MAX_BYTES, resumeProblem } from "@/lib/volunteer";

type Mode = "file" | "text";

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/**
 * Résumé, the way applicant-tracking forms do it: attach a file (drag and drop or pick),
 * or type it in. The server checks the same rules again and sniffs the file contents.
 */
export function ResumeField({ error }: { error?: string }) {
  const t = useTranslations("volunteer.form");
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<Mode>("file");
  const [file, setFile] = useState<{ name: string; size: number } | null>(null);
  const [problem, setProblem] = useState<"type" | "size" | null>(null);
  const [over, setOver] = useState(false);

  // React resets the form after each submission; files cannot be restored, so clear the chip.
  useEffect(() => {
    const form = input.current?.form;
    if (!form) return;
    const onReset = () => {
      setFile(null);
      setProblem(null);
    };
    form.addEventListener("reset", onReset);
    return () => form.removeEventListener("reset", onReset);
  }, []);

  const take = (files: FileList | null) => {
    const f = files?.[0];
    if (!f || !input.current) return;
    const issue = resumeProblem(f);
    setProblem(issue);
    if (issue) {
      input.current.value = "";
      setFile(null);
      return;
    }
    if (input.current.files !== files) {
      const dt = new DataTransfer();
      dt.items.add(f);
      input.current.files = dt.files;
    }
    setFile({ name: f.name, size: f.size });
  };

  const clear = () => {
    if (input.current) input.current.value = "";
    setFile(null);
    setProblem(null);
  };

  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setOver(false);
    take(e.dataTransfer.files);
  };

  const message = problem ? t(problem === "size" ? "resumeTooLarge" : "resumeWrongType") : error;
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;

  return (
    <fieldset className="c-fieldset resume" aria-invalid={message ? true : undefined}>
      <legend className="c-label">{t("resume")}</legend>
      <input type="hidden" name="resume_mode" value={mode} />
      <div className="resume__modes" role="radiogroup" aria-label={t("resume")}>
        {(["file", "text"] as const).map((m) => (
          <button
            key={m}
            type="button"
            role="radio"
            aria-checked={mode === m}
            className="resume__mode"
            onClick={() => setMode(m)}
          >
            {t(m === "file" ? "resumeAttach" : "resumeManual")}
          </button>
        ))}
      </div>

      <div hidden={mode !== "file"}>
        <label
          className="resume__drop"
          data-over={over || undefined}
          data-filled={file ? true : undefined}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
        >
          <input
            ref={input}
            type="file"
            name="resume"
            accept={RESUME_ACCEPT}
            className="resume__input"
            aria-describedby={[helpId, message ? errorId : ""].filter(Boolean).join(" ")}
            aria-invalid={message ? true : undefined}
            disabled={mode !== "file"}
            onChange={(e) => take(e.currentTarget.files)}
          />
          <svg className="resume__icon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
            <path d="M14 3v5h5M12 17v-6M9.5 13.5 12 11l2.5 2.5" />
          </svg>
          {file ? (
            <span className="resume__file">
              <b>{file.name}</b>
              <span>{formatSize(file.size)}</span>
            </span>
          ) : (
            <span className="resume__prompt">{t("resumeDrop")}</span>
          )}
        </label>
        {file ? (
          <button type="button" className="resume__remove" onClick={clear}>
            {t("resumeRemove")}
          </button>
        ) : null}
      </div>

      <div hidden={mode !== "text"}>
        <label className="u-visually-hidden" htmlFor={`${id}-text`}>
          {t("resumeManual")}
        </label>
        <textarea
          id={`${id}-text`}
          name="resume_text"
          className="c-textarea"
          rows={8}
          maxLength={10000}
          disabled={mode !== "text"}
          placeholder={t("resumeTextPlaceholder")}
          aria-describedby={[helpId, message ? errorId : ""].filter(Boolean).join(" ")}
          aria-invalid={message ? true : undefined}
        />
      </div>

      <p className="c-help" id={helpId}>
        {mode === "file" ? t("resumeTypes", { mb: RESUME_MAX_BYTES / 1024 / 1024 }) : t("resumeTextHint")}{" "}
        {t("resumePrivacy")}
      </p>
      {message ? (
        <p className="c-error" id={errorId} role="alert">
          {message}
        </p>
      ) : null}
    </fieldset>
  );
}
