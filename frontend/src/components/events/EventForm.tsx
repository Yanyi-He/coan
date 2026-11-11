"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { initialFormState } from "@/lib/errors";
import { useKeepValues } from "@/lib/useKeepValues";
import { createEventAction } from "@/server/actions/content";

const CATEGORIES = ["social", "networking", "career", "workshop", "info_session", "family", "wellness", "volunteering"];

/** Members propose events in either or both languages; staff can later endorse them as official. */
export function EventForm({ contactName }: { contactName: string }) {
  const t = useTranslations("events.form");
  const tc = useTranslations("common");
  const te = useTranslations("events");
  const [state, action] = useActionState(createEventAction, initialFormState);
  const keep = useKeepValues(state);
  const [online, setOnline] = useState(false);
  const err = (name: string) => (state.fields?.[name] ? t("invalid") : undefined);

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="l-stack" style={{ ["--stack" as string]: "28px" }} noValidate>
      <FormMessage state={state} />
      <fieldset className="c-card c-card--pad">
        <legend className="t-h4">{t("aboutTitle")}</legend>
        <p className="c-help" style={{ marginBottom: 16 }}>{t("bilingualHelp")}</p>
        <div className="c-field-row">
          <Field id="title_zh" label={t("titleZh")} error={err("title_zh")}>
            {(p) => <input {...p} name="title_zh" className="c-input" maxLength={200} lang="zh-CN" />}
          </Field>
          <Field id="title_en" label={t("titleEn")} error={err("title_en")}>
            {(p) => <input {...p} name="title_en" className="c-input" maxLength={200} lang="en" />}
          </Field>
        </div>
        <div className="c-field-row">
          <Field id="summary_zh" label={t("summaryZh")} help={t("summaryHelp")}>
            {(p) => <input {...p} name="summary_zh" className="c-input" maxLength={300} lang="zh-CN" />}
          </Field>
          <Field id="summary_en" label={t("summaryEn")}>
            {(p) => <input {...p} name="summary_en" className="c-input" maxLength={300} lang="en" />}
          </Field>
        </div>
        <div className="c-field-row">
          <Field id="body_zh" label={t("bodyZh")} optional optionalLabel={tc("optional")}>
            {(p) => <textarea {...p} name="body_zh" className="c-textarea" lang="zh-CN" />}
          </Field>
          <Field id="body_en" label={t("bodyEn")} optional optionalLabel={tc("optional")}>
            {(p) => <textarea {...p} name="body_en" className="c-textarea" lang="en" />}
          </Field>
        </div>
        <div className="c-field-row">
          <Field id="category" label={t("category")}>
            {(p) => (
              <select {...p} name="category" className="c-select" defaultValue="social">
                {CATEGORIES.map((c) => <option key={c} value={c}>{te(`category.${c}`)}</option>)}
              </select>
            )}
          </Field>
          <Field id="language" label={t("language")}>
            {(p) => (
              <select {...p} name="language" className="c-select" defaultValue="bilingual">
                {["bilingual", "zh", "en"].map((l) => <option key={l} value={l}>{te(`language.${l}`)}</option>)}
              </select>
            )}
          </Field>
        </div>
      </fieldset>

      <fieldset className="c-card c-card--pad">
        <legend className="t-h4">{t("whenWhere")}</legend>
        <div className="c-field-row">
          <Field id="starts_at" label={t("starts")} error={err("starts_at")}>
            {(p) => <input {...p} name="starts_at" type="datetime-local" className="c-input" required />}
          </Field>
          <Field id="ends_at" label={t("ends")} error={err("ends_at")}>
            {(p) => <input {...p} name="ends_at" type="datetime-local" className="c-input" required />}
          </Field>
        </div>
        <label className="c-check" style={{ marginTop: 20 }}>
          <input type="checkbox" name="is_online" checked={online} onChange={(e) => setOnline(e.target.checked)} />
          <span>{t("online")}</span>
        </label>
        {online ? (
          <div style={{ marginTop: 20 }}>
            <Field id="online_url" label={t("onlineUrl")} help={t("onlineUrlHelp")}>
              {(p) => <input {...p} name="online_url" type="url" className="c-input" placeholder="https://" />}
            </Field>
          </div>
        ) : (
          <div style={{ marginTop: 20 }}>
            <div className="c-field-row">
              <Field id="venue_name" label={t("venue")} error={err("address")}>
                {(p) => <input {...p} name="venue_name" className="c-input" />}
              </Field>
              <Field id="city" label={t("city")}>
                {(p) => <input {...p} name="city" className="c-input" defaultValue="Toronto" />}
              </Field>
            </div>
            <Field id="address" label={t("address")}>
              {(p) => <input {...p} name="address" className="c-input" autoComplete="street-address" />}
            </Field>
          </div>
        )}
        <div className="c-field-row" style={{ marginTop: 20 }}>
          <Field id="capacity" label={t("capacity")} error={err("capacity")}>
            {(p) => <input {...p} name="capacity" type="number" min={1} max={2000} defaultValue={20} className="c-input" />}
          </Field>
          <Field id="price" label={t("price")} help={t("priceHelp")}>
            {(p) => <input {...p} name="price" type="number" min={0} step="0.01" defaultValue={0} className="c-input" />}
          </Field>
        </div>
      </fieldset>

      <fieldset className="c-card c-card--pad">
        <legend className="t-h4">{t("contactTitle")}</legend>
        <Field id="contact_name" label={t("contactName")} error={err("contact_name")}>
          {(p) => <input {...p} name="contact_name" className="c-input" defaultValue={contactName} required />}
        </Field>
        <div className="c-field-row">
          <Field id="contact_email" label={t("contactEmail")} error={err("contact_email")}>
            {(p) => <input {...p} name="contact_email" type="email" className="c-input" />}
          </Field>
          <Field id="contact_phone" label={t("contactPhone")} optional optionalLabel={tc("optional")}>
            {(p) => <input {...p} name="contact_phone" type="tel" className="c-input" />}
          </Field>
        </div>
      </fieldset>

      <div className="l-cluster" style={{ justifyContent: "space-between" }}>
        <p className="t-meta" style={{ maxWidth: "52ch" }}>{t("reviewNote")}</p>
        <SubmitButton pendingLabel={t("pending")}>{t("submit")}</SubmitButton>
      </div>
    </form>
  );
}
