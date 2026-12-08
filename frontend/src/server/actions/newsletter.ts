"use server";

import { getTranslations } from "next-intl/server";
import { z } from "zod";

import { type FormState, toFormState } from "@/lib/errors";

import { backend } from "../backend";

const subscribeSchema = z.object({
  email: z.string().trim().email().max(254),
  consent: z.literal("on"),
  website: z.string().max(200).default(""),
});

/**
 * Double opt-in: the API stores the request with the exact consent wording shown (CASL records)
 * and emails a confirmation link. Nobody is subscribed until they click it.
 */
export async function subscribeNewsletterAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = subscribeSchema.safeParse(Object.fromEntries(form.entries()));
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  const t = await getTranslations("footer");
  try {
    await backend("/newsletter/subscribe", {
      method: "POST",
      body: { email: parsed.data.email, consent: true, consent_text: t("newsletterConsent"), website: parsed.data.website },
    });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}

const tokenSchema = z.object({ token: z.string().min(10).max(400) });

async function postToken(path: string, form: FormData): Promise<FormState> {
  const parsed = tokenSchema.safeParse(Object.fromEntries(form.entries()));
  if (!parsed.success) return { ok: false, code: "invalid_link" };
  try {
    await backend(path, { method: "POST", body: { token: parsed.data.token } });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}

export async function confirmNewsletterAction(_prev: FormState, form: FormData): Promise<FormState> {
  return postToken("/newsletter/confirm", form);
}

export async function unsubscribeNewsletterAction(_prev: FormState, form: FormData): Promise<FormState> {
  return postToken("/newsletter/unsubscribe", form);
}
