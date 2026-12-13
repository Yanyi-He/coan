"use client";

import { useTranslations } from "next-intl";
import { useActionState, useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { AvatarPicker } from "@/components/ui/AvatarPicker";
import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { avatarSrc, isPresetSrc } from "@/content/avatars";
import { type FormState, initialFormState } from "@/lib/errors";
import type { Me } from "@/lib/types";
import { useRefreshSession, useRefreshSessionOnLeave } from "@/lib/useSession";
import { useKeepValues } from "@/lib/useKeepValues";
import {
  changePasswordAction,
  chooseAvatarAction,
  deleteAccountAction,
  updateProfileAction,
} from "@/server/actions/account";

const PROVINCES = ["", "AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"];

export function ProfileSettings({ me }: { me: Me }) {
  const t = useTranslations("account.settings");
  const tc = useTranslations("common");
  const [state, action] = useActionState(updateProfileAction, initialFormState);
  const keep = useKeepValues(state);
  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="c-card c-card--pad" noValidate>
      <h2 className="t-h4" style={{ marginBottom: 20 }}>{t("profile")}</h2>
      <FormMessage state={state} success={t("saved")} />
      <div style={{ marginTop: 12 }}>
        <Field id="display_name" label={t("displayName")}>
          {(p) => <input {...p} name="display_name" className="c-input" defaultValue={me.display_name} maxLength={60} required />}
        </Field>
        {me.name_latin ? (
          <Field id="name_latin" label={t("nameLatin")} help={t("nameLatinHelp")} error={state.fields?.name_latin}>
            {(p) => <input {...p} name="name_latin" className="c-input" defaultValue={me.name_latin} maxLength={60} lang="en" />}
          </Field>
        ) : null}
        <Field id="bio" label={t("bio")} help={t("bioHelp")} optional optionalLabel={tc("optional")}>
          {(p) => <textarea {...p} name="bio" className="c-textarea" style={{ minHeight: 96 }} defaultValue={me.bio} maxLength={280} />}
        </Field>
        <div className="c-field-row">
          <Field id="city" label={t("city")}>
            {(p) => <input {...p} name="city" className="c-input" defaultValue={me.city} />}
          </Field>
          <Field id="province" label={t("province")}>
            {(p) => (
              <select {...p} name="province" className="c-select" defaultValue={me.province}>
                {PROVINCES.map((code) => <option key={code} value={code}>{code || "—"}</option>)}
              </select>
            )}
          </Field>
          <Field id="arrived_year" label={t("arrived")} optional optionalLabel={tc("optional")}>
            {(p) => <input {...p} name="arrived_year" type="number" min={1950} max={2100} className="c-input" defaultValue={me.arrived_year ?? ""} />}
          </Field>
        </div>
        <Field id="preferred_language" label={t("language")} help={t("languageHelp")}>
          {(p) => (
            <select {...p} name="preferred_language" className="c-select" defaultValue={me.preferred_language}>
              <option value="en">{tc("languageNames.en")}</option>
              <option value="zh">{tc("languageNames.zh")}</option>
            </select>
          )}
        </Field>
        <label className="c-check" style={{ marginTop: 20 }}>
          <input type="checkbox" name="marketing_opt_in" defaultChecked={me.marketing_opt_in} />
          <span>{t("newsletter")}</span>
        </label>
      </div>
      <div style={{ marginTop: 24 }}>
        <SubmitButton pendingLabel={t("saving")} variant="ink">{t("save")}</SubmitButton>
      </div>
    </form>
  );
}

export function AvatarSettings({ me }: { me: Me }) {
  const t = useTranslations("account.settings");
  const ta = useTranslations("avatars");
  const refreshSession = useRefreshSession();
  const input = useRef<HTMLInputElement>(null);
  const [src, setSrc] = useState(me.avatar);
  const [choice, setChoice] = useState(isPresetSrc(me.avatar) ? me.avatar_preset : "");
  const [status, setStatus] = useState<"idle" | "uploading" | "error">("idle");
  const [state, action] = useActionState(async (prev: FormState, form: FormData) => {
    const result = await chooseAvatarAction(prev, form);
    if (result.ok) {
      setSrc(avatarSrc(String(form.get("avatar_preset"))));
      refreshSession();
    }
    return result;
  }, initialFormState);

  async function upload(file: File) {
    setStatus("uploading");
    const body = new FormData();
    body.append("avatar", file);
    const res = await fetch("/api/bff/me/avatar", { method: "POST", body });
    if (!res.ok) return setStatus("error");
    const me2 = (await res.json()) as Me;
    setSrc(me2.avatar);
    setChoice("");
    setStatus("idle");
    refreshSession();
  }

  const preview = choice ? avatarSrc(choice) : src;
  const unchanged = !choice || preview === src;

  return (
    <div className="c-card c-card--pad l-stack">
      <h2 className="t-h4">{t("avatar")}</h2>
      <div className="l-cluster">
        <Avatar name={me.display_name || me.username} src={preview} size="lg" />
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="u-visually-hidden" id="avatar-file"
          onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        <label htmlFor="avatar-file" className="c-btn c-btn--secondary">{status === "uploading" ? t("uploading") : t("upload")}</label>
      </div>
      <p className="c-help">{t("avatarHelp")}</p>
      {status === "error" ? <p className="c-error" role="alert">{t("uploadFailed")}</p> : null}
      <form action={action} className="l-stack" style={{ ["--stack" as string]: "12px" }}>
        <AvatarPicker legend={ta("settingsLegend")} value={choice} onChange={setChoice} />
        <FormMessage state={state} success={ta("saved")} />
        <div>
          <button type="submit" className="c-btn c-btn--secondary" disabled={unchanged}>{ta("use")}</button>
        </div>
      </form>
    </div>
  );
}

export function PasswordSettings() {
  const t = useTranslations("account.settings");
  const [state, action] = useActionState(changePasswordAction, initialFormState);
  const keep = useKeepValues(state);
  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="c-card c-card--pad">
      <h2 className="t-h4" style={{ marginBottom: 20 }}>{t("password")}</h2>
      <FormMessage state={state} success={t("passwordChanged")} />
      <div style={{ marginTop: 12 }}>
        <Field id="current_password" label={t("currentPassword")}>
          {(p) => <input {...p} name="current_password" type="password" className="c-input" autoComplete="current-password" required />}
        </Field>
        <Field id="new_password" label={t("newPassword")} help={t("passwordHelp")}>
          {(p) => <input {...p} name="new_password" type="password" className="c-input" autoComplete="new-password" minLength={10} required />}
        </Field>
      </div>
      <div style={{ marginTop: 24 }}>
        <SubmitButton pendingLabel={t("saving")} variant="secondary">{t("changePassword")}</SubmitButton>
      </div>
    </form>
  );
}

/** A copy of everything stored about the account, as JSON (PIPEDA principle 9). */
export function DataSettings() {
  const t = useTranslations("account.settings.data");
  return (
    <section className="c-card c-card--pad" aria-labelledby="data-title">
      <h2 id="data-title" className="t-h4" style={{ marginBottom: 12 }}>{t("title")}</h2>
      <p className="t-small">{t("body")}</p>
      <div style={{ marginTop: 20 }}>
        {/* A plain link: the BFF proxy streams the file with Django's Content-Disposition */}
        <a className="c-btn c-btn--secondary" href="/api/bff/me/export" download>
          {t("download")}
        </a>
      </div>
    </section>
  );
}

export function CloseAccount() {
  const t = useTranslations("account.settings.close");
  const [state, action] = useActionState(deleteAccountAction, initialFormState);
  // The form unmounts only after the action has ended the session and redirected to /goodbye
  useRefreshSessionOnLeave();
  const err = (name: string) => (state.fields?.[name] ? t(`errors.${name}`) : undefined);
  return (
    <form action={action} className="c-card c-card--pad close-account" aria-labelledby="close-title" noValidate>
      <h2 id="close-title" className="t-h4" style={{ marginBottom: 12 }}>{t("title")}</h2>
      <ul className="close-account__terms t-small">
        <li>{t("deleted")}</li>
        <li>{t("withdrawn")}</li>
        <li>{t("kept")}</li>
      </ul>
      <FormMessage state={state} />
      <div style={{ marginTop: 12 }}>
        <Field id="close_password" label={t("password")} error={err("password")}>
          {(p) => <input {...p} name="password" type="password" className="c-input" autoComplete="current-password" required />}
        </Field>
      </div>
      <label className="c-check" style={{ marginTop: 16 }}>
        <input type="checkbox" name="confirm" required aria-invalid={err("confirm") ? true : undefined} />
        <span>{t("confirm")}</span>
      </label>
      {err("confirm") ? <p className="c-error" role="alert">{err("confirm")}</p> : null}
      <div style={{ marginTop: 24 }}>
        <SubmitButton pendingLabel={t("pending")} variant="danger">{t("submit")}</SubmitButton>
      </div>
    </form>
  );
}

