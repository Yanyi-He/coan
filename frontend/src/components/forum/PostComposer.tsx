"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";

import { Field } from "@/components/ui/Field";
import { FormMessage } from "@/components/ui/FormMessage";
import { SubmitButton } from "@/components/ui/SubmitButton";
import { initialFormState } from "@/lib/errors";
import type { Community } from "@/lib/types";
import { useKeepValues } from "@/lib/useKeepValues";
import { createPostAction } from "@/server/actions/content";

export function PostComposer({ communities, initialCommunity }: { communities: Community[]; initialCommunity?: string }) {
  const t = useTranslations("forum.composer");
  const tc = useTranslations("common");
  const [state, action] = useActionState(createPostAction, initialFormState);
  const keep = useKeepValues(state);
  const [kind, setKind] = useState<"text" | "question" | "link">("question");
  const err = (name: string) => (state.fields?.[name] ? t(`errors.${name}`) : undefined);

  return (
    <form ref={keep.ref} onSubmit={keep.onSubmit} action={action} className="c-card c-card--pad" noValidate>
      <FormMessage state={state} />
      <fieldset style={{ border: 0, padding: 0, margin: "0 0 20px" }}>
        <legend className="c-label" style={{ marginBottom: 8 }}>{t("kind")}</legend>
        <div className="c-options">
          {(["question", "text", "link"] as const).map((k) => (
            <label key={k} className="c-option">
              <input type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
              <span>{t(`kinds.${k}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <Field id="community" label={t("community")} error={err("community")}>
        {(p) => (
          <select {...p} name="community" className="c-select" defaultValue={initialCommunity ?? communities[0]?.slug} required>
            {communities.map((c) => (
              <option key={c.slug} value={c.slug}>{c.name}</option>
            ))}
          </select>
        )}
      </Field>
      <Field id="title" label={t("title")} help={kind === "question" ? t("titleHelpQuestion") : undefined} error={err("title")}>
        {(p) => <input {...p} name="title" className="c-input" maxLength={200} required />}
      </Field>
      {kind === "link" ? (
        <Field id="url" label={t("url")} error={err("url")}>
          {(p) => <input {...p} name="url" type="url" className="c-input" placeholder="https://" required />}
        </Field>
      ) : null}
      <Field id="body" label={t("body")} help={t("bodyHelp")} optional={kind === "link"} optionalLabel={tc("optional")}>
        {(p) => <textarea {...p} name="body" className="c-textarea" rows={10} maxLength={40000} />}
      </Field>
      <Field id="flair" label={t("flair")} optional optionalLabel={tc("optional")} help={t("flairHelp")}>
        {(p) => <input {...p} name="flair" className="c-input" maxLength={32} />}
      </Field>
      <div className="l-cluster" style={{ marginTop: 28, justifyContent: "space-between" }}>
        <p className="t-meta">{t("pointsNote")}</p>
        <SubmitButton pendingLabel={t("pending")}>{t("submit")}</SubmitButton>
      </div>
    </form>
  );
}
