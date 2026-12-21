"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { Field } from "@/components/ui/Field";
import { FileInput } from "@/components/ui/FileInput";
import { Turnstile } from "@/components/ui/Turnstile";
import { Link } from "@/i18n/navigation";
import { ApiError } from "@/lib/errors";

const CATEGORIES = ["clothing", "furniture", "kitchen", "electronics", "books", "kids", "sports", "other"];
const CONDITIONS = ["new", "like_new", "good", "fair"];
const BANDS = ["s", "m", "l"] as const;

export function DonationForm() {
  const t = useTranslations("shop.donate");
  const te = useTranslations("errors");
  const [handover, setHandover] = useState<"dropoff" | "pickup">("dropoff");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setState("sending");
    setError(null);
    // Multipart straight through the BFF proxy so photos stream to Django.
    const res = await fetch("/api/bff/shop/donations", { method: "POST", body: new FormData(e.currentTarget) });
    if (res.ok) return setState("sent");
    const body = await res.json().catch(() => ({}));
    const err = new ApiError(res.status, body.error);
    setError(te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("validation"));
    setState("idle");
  }

  if (state === "sent") {
    return (
      <div className="c-card c-card--pad l-stack">
        <h2 className="t-h3">{t("thanksTitle")}</h2>
        <p>{t("thanksBody")}</p>
        <Link className="c-btn" href="/account/orders">{t("track")}</Link>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="c-card c-card--pad" encType="multipart/form-data">
      {error ? <p className="c-notice c-notice--error" role="alert" style={{ marginBottom: 20 }}>{error}</p> : null}
      <Field id="title" label={t("item")}>
        {(p) => <input {...p} name="title" className="c-input" maxLength={120} required />}
      </Field>
      <Field id="description" label={t("description")} help={t("descriptionHelp")}>
        {(p) => <textarea {...p} name="description" className="c-textarea" maxLength={1500} required />}
      </Field>
      <div className="c-field-row">
        <Field id="category" label={t("category")}>
          {(p) => (
            <select {...p} name="category" className="c-select">
              {CATEGORIES.map((c) => <option key={c} value={c}>{t(`categories.${c}`)}</option>)}
            </select>
          )}
        </Field>
        <Field id="condition" label={t("condition")}>
          {(p) => (
            <select {...p} name="condition" className="c-select" defaultValue="good">
              {CONDITIONS.map((c) => <option key={c} value={c}>{t(`conditions.${c}`)}</option>)}
            </select>
          )}
        </Field>
      </div>
      <fieldset style={{ border: 0, padding: 0, margin: "20px 0 0" }}>
        <legend className="c-label" style={{ marginBottom: 8 }}>{t("value")}</legend>
        <div className="c-options">
          {BANDS.map((b) => (
            <label key={b} className="c-option">
              <input type="radio" name="value_band" value={b} defaultChecked={b === "s"} />
              <span>{t(`bands.${b}`)}</span>
            </label>
          ))}
        </div>
        <p className="c-help" style={{ marginTop: 8 }}>{t("valueHelp")}</p>
      </fieldset>
      <fieldset style={{ border: 0, padding: 0, margin: "20px 0 0" }}>
        <legend className="c-label" style={{ marginBottom: 8 }}>{t("handover")}</legend>
        <div className="c-options">
          {(["dropoff", "pickup"] as const).map((h) => (
            <label key={h} className="c-option">
              <input type="radio" name="handover" value={h} checked={handover === h} onChange={() => setHandover(h)} />
              <span>{t(`handovers.${h}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {handover === "pickup" ? (
        <div style={{ marginTop: 20 }}>
          <Field id="pickup_area" label={t("pickupArea")} help={t("pickupHelp")}>
            {(p) => <input {...p} name="pickup_area" className="c-input" maxLength={120} />}
          </Field>
        </div>
      ) : null}
      <div style={{ marginTop: 20 }}>
        <Field id="photos" label={t("photos")} help={t("photosHelp")}>
          {(p) => <FileInput {...p} name="photos" accept="image/jpeg,image/png,image/webp" multiple />}
        </Field>
      </div>
      <Turnstile action="donate" resetKey={error} />
      <div className="l-cluster" style={{ marginTop: 28, justifyContent: "flex-end" }}>
        <button type="submit" className="c-btn c-btn--primary c-btn--lg" disabled={state === "sending"}>
          {state === "sending" ? t("sending") : t("submit")}
        </button>
      </div>
    </form>
  );
}
