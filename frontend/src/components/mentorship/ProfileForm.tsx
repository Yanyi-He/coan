"use client";

import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, type ReactNode, useState } from "react";

import { AvatarPicker } from "@/components/ui/AvatarPicker";
import { Field } from "@/components/ui/Field";
import { avatarSrc, isPresetSrc } from "@/content/avatars";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { AGE_RANGES, CONTACT_METHODS, EDUCATION, GENDERS, INDUSTRIES, LANGUAGES, STATUSES, TOPICS } from "@/lib/mentorship";
import { ownName } from "@/lib/names";
import type { MentorshipProfile, PublicProfile } from "@/lib/types";
import { useRefreshSession } from "@/lib/useSession";

import { PersonCard } from "./PersonCard";

type Role = "mentor" | "mentee";

export interface ApplicantAccount {
  username: string;
  display_name: string;
  name_latin: string;
  avatar: string | null;
  avatar_preset: string;
}

/** Fields the live preview card follows as the applicant types. */
interface Draft {
  display_name: string;
  avatar_preset: string;
  headline: string;
  bio: string;
  occupation: string;
  industry: string;
  city: string;
  province: string;
  years_in_canada: number;
}

/**
 * Mentor / mentee application. Fields are grouped by who can see them (public card, used
 * for matching only, private contact) and the form ends with a preview of the public card
 * and an explicit consent to list it.
 */
export function ProfileForm({ role, existing, defaults, me }: {
  role: Role;
  existing: MentorshipProfile | null;
  defaults: { city: string; province: string };
  me: ApplicantAccount | null;
}) {
  const t = useTranslations("mentorship");
  const locale = useLocale();
  const tf = useTranslations("mentorship.form");
  const te = useTranslations("errors");
  const refreshSession = useRefreshSession();
  const photo = me?.avatar && !isPresetSrc(me.avatar) ? me.avatar : null;
  const [topics, setTopics] = useState<string[]>(existing ? (role === "mentor" ? existing.offers : existing.needs) : []);
  const [languages, setLanguages] = useState<string[]>(existing?.languages ?? ["zh"]);
  const [status, setStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [consentMissing, setConsentMissing] = useState(false);
  const [draft, setDraft] = useState<Draft>({
    display_name: me?.display_name ?? "",
    avatar_preset: photo ? "" : (me?.avatar_preset ?? ""),
    headline: existing?.headline ?? "",
    bio: existing?.bio ?? "",
    occupation: existing?.occupation ?? "",
    industry: existing?.industry ?? INDUSTRIES[0],
    city: existing?.city ?? defaults.city,
    province: existing?.province ?? defaults.province,
    years_in_canada: existing?.years_in_canada ?? 0,
  });

  const toggle = (list: string[], value: string, max = 8) =>
    list.includes(value) ? list.filter((v) => v !== value) : list.length < max ? [...list, value] : list;

  function sync(form: HTMLFormElement) {
    const f = new FormData(form);
    const s = (k: string) => String(f.get(k) ?? "");
    setDraft({
      display_name: s("display_name"),
      avatar_preset: s("avatar_preset"),
      headline: s("headline"),
      bio: s("bio"),
      occupation: s("occupation"),
      industry: s("industry"),
      city: s("city"),
      province: s("province"),
      years_in_canada: Number(f.get("years_in_canada") || 0),
    });
    if (f.get("public_consent") === "on" && consentMissing) {
      setConsentMissing(false);
      setError(null);
    }
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (form.get("public_consent") !== "on") {
      setConsentMissing(true);
      setError(te("codes.public_consent_required"));
      return;
    }
    const body = {
      ...Object.fromEntries(form),
      years_in_canada: Number(form.get("years_in_canada") || 0),
      capacity: Number(form.get("capacity") || 1),
      is_open: form.get("is_open") === "on",
      public_consent: true,
      languages,
      [role === "mentor" ? "offers" : "needs"]: topics,
    };
    setStatus("saving");
    setError(null);
    setFieldErrors({});
    try {
      await api(`/mentorship/profile/${role}`, { method: "PUT", json: body });
      setStatus("saved");
      refreshSession();
      window.scrollTo({ top: 0 });
    } catch (err) {
      setStatus("idle");
      if (err instanceof ApiError) {
        const f: Record<string, string> = {};
        for (const k of Object.keys(err.fields)) f[k] = tf("invalid");
        setFieldErrors(f);
        if (err.code === "public_consent_required") setConsentMissing(true);
      }
      setError(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("validation"));
    }
  }

  if (status === "saved") {
    return (
      <div className="c-card c-card--pad l-stack" role="status">
        <h2 className="t-h3">{existing ? tf("updatedTitle") : tf("createdTitle")}</h2>
        <p>{role === "mentor" ? tf("createdMentor") : tf("createdMentee")}</p>
        <p className="t-meta">{tf("createdMail")}</p>
        <div className="l-cluster">
          <Link className="c-btn" href={`/mentorship/people?role=${role}`}>{tf("goDirectory")}</Link>
          <Link className="c-btn c-btn--secondary" href={role === "mentor" ? "/mentorship/matches" : "/mentorship"}>
            {role === "mentor" ? tf("goRequests") : tf("goRecommended")}
          </Link>
        </div>
      </div>
    );
  }

  const select = (name: string, options: readonly string[], ns: string, value?: string) => (
    <Field id={name} label={tf(name)} error={fieldErrors[name]}>
      {(p) => (
        <select {...p} name={name} className="c-select" defaultValue={value ?? options[0]}>
          {options.map((o) => <option key={o} value={o}>{t(`${ns}.${o}`)}</option>)}
        </select>
      )}
    </Field>
  );

  const legend = (title: string, vis: "public" | "matching" | "private") => (
    <legend className="apply-legend">
      <span className="t-h4">{title}</span>
      <span className={`vis-tag vis-tag--${vis}`}>{tf(`vis.${vis}`)}</span>
    </legend>
  );

  const previewAvatar = draft.avatar_preset ? avatarSrc(draft.avatar_preset) : photo ?? (me?.avatar_preset ? avatarSrc(me.avatar_preset) : null);
  const preview: PublicProfile = {
    id: "preview",
    role,
    // An unchanged nickname previews as the public card shows it on this site (pinyin on the English site)
    user: {
      id: 0,
      username: me?.username ?? "",
      display_name: me && draft.display_name.trim() === me.display_name ? ownName(me, locale) : draft.display_name.trim(),
      avatar: previewAvatar,
      level: null,
    },
    headline: draft.headline.trim() || tf("previewHeadline"),
    bio: draft.bio.trim(),
    topics,
    occupation: draft.occupation.trim(),
    industry: draft.industry,
    city: draft.city.trim(),
    province: draft.province.trim().toUpperCase(),
    languages,
    years_in_canada: draft.years_in_canada,
    is_open: true,
    spots_left: role === "mentor" ? Math.max(existing?.capacity ?? 2, 1) : null,
    created_at: "",
  };

  return (
    <form onSubmit={submit} onChange={(e) => sync(e.currentTarget)} className="l-stack apply-form" style={{ ["--stack" as string]: "28px" }} noValidate>
      <div className="c-notice apply-notice">
        <p><strong>{tf("noticeTitle")}</strong> {tf("noticePublic")}</p>
        <p>{tf("noticePrivate")}</p>
      </div>
      {error ? <p className="c-notice c-notice--error" role="alert">{error}</p> : null}

      <fieldset className="c-card c-card--pad">
        {legend(tf("publicTitle"), "public")}
        <div className="c-field-row">
          <Field id="display_name" label={tf("nickname")} help={tf("nicknameHelp")} error={fieldErrors.display_name}>
            {(p) => <input {...p} name="display_name" className="c-input" maxLength={60} autoComplete="nickname" defaultValue={me?.display_name} required />}
          </Field>
          <Field id="headline" label={tf("headline")} help={role === "mentor" ? tf("headlineHelpMentor") : tf("headlineHelpMentee")} error={fieldErrors.headline}>
            {(p) => <input {...p} name="headline" className="c-input" maxLength={120} defaultValue={existing?.headline} required />}
          </Field>
        </div>
        <AvatarPicker
          legend={tf("avatar")}
          help={photo ? tf("avatarHelpPhoto") : tf("avatarHelp")}
          photo={photo}
          defaultValue={draft.avatar_preset}
          error={fieldErrors.avatar_preset}
        />
        <div className="c-field-row">
          <Field id="occupation" label={tf("occupation")} error={fieldErrors.occupation}>
            {(p) => <input {...p} name="occupation" className="c-input" maxLength={100} defaultValue={existing?.occupation} required />}
          </Field>
          {select("industry", INDUSTRIES, "industries", existing?.industry)}
        </div>
        <div className="c-field-row">
          <Field id="city" label={tf("city")} error={fieldErrors.city}>
            {(p) => <input {...p} name="city" className="c-input" defaultValue={existing?.city ?? defaults.city} required />}
          </Field>
          <Field id="province" label={tf("province")}>
            {(p) => <input {...p} name="province" className="c-input" maxLength={2} defaultValue={existing?.province ?? defaults.province} />}
          </Field>
          <Field id="years_in_canada" label={tf("years")}>
            {(p) => <input {...p} name="years_in_canada" type="number" min={0} max={80} className="c-input" defaultValue={existing?.years_in_canada ?? 0} />}
          </Field>
        </div>
        <fieldset className="apply-subset">
          <legend className="c-label">{tf("languages")}</legend>
          <div className="c-options">
            {LANGUAGES.map((l) => (
              <label key={l} className="c-option">
                <input type="checkbox" checked={languages.includes(l)} onChange={() => setLanguages((x) => toggle(x, l, 4))} />
                <span>{t(`languages.${l}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </fieldset>

      <fieldset className="c-card c-card--pad">
        {legend(role === "mentor" ? tf("offersTitle") : tf("needsTitle"), "public")}
        <p className="c-help" style={{ marginBottom: 12 }}>{tf("topicsHelp")}</p>
        <div className="c-options">
          {TOPICS.map((x) => (
            <label key={x} className="c-option">
              <input type="checkbox" checked={topics.includes(x)} onChange={() => setTopics((cur) => toggle(cur, x))} />
              <span>{t(`topics.${x}`)}</span>
            </label>
          ))}
        </div>
        <div style={{ marginTop: 20 }}>
          <Field id="bio" label={role === "mentor" ? tf("bioMentor") : tf("bioMentee")} help={tf("bioHelp")} error={fieldErrors.bio}>
            {(p) => <textarea {...p} name="bio" className="c-textarea" maxLength={1500} defaultValue={existing?.bio} required />}
          </Field>
        </div>
        {role === "mentor" ? (
          <div className="c-field-row" style={{ marginTop: 20 }}>
            <Field id="capacity" label={tf("capacity")} help={tf("capacityHelp")}>
              {(p) => <input {...p} name="capacity" type="number" min={1} max={8} className="c-input" defaultValue={existing?.capacity ?? 2} />}
            </Field>
            <label className="c-check" style={{ alignSelf: "end", paddingBottom: 12 }}>
              <input type="checkbox" name="is_open" defaultChecked={existing?.is_open ?? true} />
              <span>{tf("isOpen")}</span>
            </label>
          </div>
        ) : (
          <input type="hidden" name="is_open" value="on" />
        )}
      </fieldset>

      <fieldset className="c-card c-card--pad">
        {legend(tf("matchingTitle"), "matching")}
        <p className="c-help" style={{ marginBottom: 12 }}>{tf("matchingHelp")}</p>
        <div className="c-field-row">
          {select("education", EDUCATION, "education", existing?.education)}
          {select("immigration_status", STATUSES, "statuses", existing?.immigration_status)}
        </div>
        <div className="c-field-row">
          {select("age_range", AGE_RANGES, "ages", existing?.age_range ?? "undisclosed")}
          {select("gender", GENDERS, "genders", existing?.gender ?? "undisclosed")}
        </div>
      </fieldset>

      <fieldset className="c-card c-card--pad">
        {legend(tf("contactTitle"), "private")}
        <p className="c-help" style={{ marginBottom: 12 }}>{tf("contactPrivacy")}</p>
        <div className="c-field-row">
          {select("contact_method", CONTACT_METHODS, "contactMethods", existing?.contact_method)}
          <Field id="contact_value" label={tf("contact_value")} error={fieldErrors.contact_value}>
            {(p) => <input {...p} name="contact_value" className="c-input" maxLength={120} defaultValue={existing?.contact_value} required />}
          </Field>
        </div>
      </fieldset>

      <section className="c-card c-card--pad apply-review" aria-labelledby="review-h">
        <h2 id="review-h" className="t-h4">{tf("previewTitle")}</h2>
        <p className="c-help">{tf("previewHelp")}</p>
        <div className="apply-review__card">
          <PersonCard person={preview} preview />
        </div>
        <Consent missing={consentMissing} defaultChecked={Boolean(existing?.public_consent_at)}>
          {tf("consent")}
        </Consent>
      </section>

      <div className="l-cluster" style={{ justifyContent: "space-between" }}>
        <p className="t-meta">{role === "mentor" ? tf("pointsMentor") : tf("pointsMentee")}</p>
        <button type="submit" className="c-btn c-btn--primary c-btn--lg" disabled={status === "saving" || topics.length === 0 || languages.length === 0}>
          {status === "saving" ? tf("saving") : existing ? tf("update") : tf("submit")}
        </button>
      </div>
    </form>
  );
}

function Consent({ missing, defaultChecked, children }: { missing: boolean; defaultChecked: boolean; children: ReactNode }) {
  const tf = useTranslations("mentorship.form");
  return (
    <div className={missing ? "apply-consent is-missing" : "apply-consent"}>
      <label className="c-check">
        <input type="checkbox" name="public_consent" defaultChecked={defaultChecked} required aria-invalid={missing || undefined}
          aria-describedby={missing ? "consent-error" : undefined} />
        <span>{children}</span>
      </label>
      {missing ? <p id="consent-error" className="c-error">{tf("consentRequired")}</p> : null}
    </div>
  );
}
