"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FileInput } from "@/components/ui/FileInput";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { JD_MAX, JD_MIN, type ReviewDetail, uploadProblem } from "@/lib/career";
import { ApiError } from "@/lib/errors";

interface Job { id: number; title: string; titleLang?: "en" | "zh"; company: string; hasDescription: boolean }

/** Upload a résumé, choose the job, agree, start. The server checks everything again. */
export function ReviewForm({ job }: { job: Job | null }) {
  const t = useTranslations("assistant.career.form");
  const te = useTranslations("errors");
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [jd, setJd] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<string | null>(null);
  const jdOptional = Boolean(job?.hasDescription);

  function check(): Record<string, string> {
    const out: Record<string, string> = {};
    if (!file) out.resume = t("errors.resumeMissing");
    else {
      const problem = uploadProblem(file);
      if (problem) out.resume = t(`errors.resumeProblem.${problem}`);
    }
    const text = jd.trim();
    if (!(jdOptional && !text) && (text.length < JD_MIN || text.length > JD_MAX)) out.jd = t("errors.jd");
    if (!consent) out.consent = t("errors.consent");
    return out;
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = check();
    setErrors(found);
    setFailure(null);
    if (Object.keys(found).length || !file) return;
    const body = new FormData();
    body.append("resume", file, file.name);
    if (jd.trim()) body.append("jd_text", jd.trim());
    if (job) body.append("job", String(job.id));
    body.append("consent", "true");
    setBusy(true);
    try {
      const review = await api<ReviewDetail>("/career/reviews", { method: "POST", body });
      router.push(`/assistant/career/reviews/${review.id}`);
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.code === "validation_error") {
        const fields: Record<string, string> = {};
        if (err.fieldError("resume")) fields.resume = t("errors.resumeProblem.type");
        if (err.fieldError("jd_text")) fields.jd = t("errors.jd");
        if (err.fieldError("job")) fields.jd = t("errors.job");
        setErrors(fields);
        if (!Object.keys(fields).length) setFailure(te("generic"));
      } else if (err instanceof ApiError && te.has(`codes.${err.code}`)) {
        setFailure(te(`codes.${err.code}`));
      } else {
        setFailure(te("generic"));
      }
    }
  }

  return (
    <form className="cr-form" onSubmit={submit} noValidate aria-describedby={failure ? "cr-failure" : undefined}>
      <div className="cr-field">
        <label className="cr-label" htmlFor="cr-resume">{t("resume")}</label>
        <FileInput
          id="cr-resume"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          aria-invalid={Boolean(errors.resume)}
          aria-describedby="cr-resume-hint"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <p id="cr-resume-hint" className={errors.resume ? "cr-hint cr-hint--error" : "cr-hint"}>{errors.resume ?? t("resumeHint")}</p>
      </div>

      <div className="cr-field">
        <label className="cr-label" htmlFor="cr-jd">{job ? t("jdForJob") : t("jd")}</label>
        {job ? <p className="cr-job"><span {...(job.titleLang === "en" ? { lang: "en" } : {})}>{job.title}</span> · <span translate="no">{job.company}</span></p> : null}
        <textarea
          id="cr-jd"
          className="c-textarea cr-jd"
          rows={job ? 5 : 10}
          maxLength={JD_MAX}
          value={jd}
          placeholder={jdOptional ? t("jdOptional") : t("jdPlaceholder")}
          aria-invalid={Boolean(errors.jd)}
          aria-describedby="cr-jd-hint"
          onChange={(e) => setJd(e.target.value)}
        />
        <p id="cr-jd-hint" className={errors.jd ? "cr-hint cr-hint--error" : "cr-hint"}>
          {errors.jd ?? t("jdHint", { min: JD_MIN })}
        </p>
      </div>

      <div className="cr-field">
        <label className="cr-consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} aria-invalid={Boolean(errors.consent)} />
          <span>{t("consent")}</span>
        </label>
        {errors.consent ? <p className="cr-hint cr-hint--error">{errors.consent}</p> : null}
      </div>

      {failure ? <p id="cr-failure" className="c-notice c-notice--error" role="alert">{failure}</p> : null}
      <div className="cr-actions">
        <button type="submit" className="c-btn c-btn--action c-btn--lg" disabled={busy}>
          {busy ? t("submitting") : t("submit")}
        </button>
        <p className="cr-hint">{t("limits")}</p>
      </div>
    </form>
  );
}
