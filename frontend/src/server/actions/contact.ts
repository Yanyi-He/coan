"use server";

import { z } from "zod";

import { CONTACT_MESSAGE_MAX, CONTACT_MESSAGE_MIN, CONTACT_TOPICS } from "@/lib/contact";
import { type FormState, toFormState } from "@/lib/errors";

import { backend } from "../backend";

const schema = z.object({
  name: z.string().trim().min(1).max(80),
  email: z.string().trim().email().max(254),
  topic: z.enum(CONTACT_TOPICS),
  message: z.string().trim().min(CONTACT_MESSAGE_MIN).max(CONTACT_MESSAGE_MAX),
  consent: z.literal("on"),
  website: z.string().max(200).default(""),
  turnstile_token: z.string().max(2048).optional(),
});

/** Same rules as the API; the honeypot (`website`) is forwarded so the API decides what to drop. */
export async function sendContactAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = schema.safeParse(Object.fromEntries(form.entries()));
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  const { name, email, topic, message, website, turnstile_token } = parsed.data;
  try {
    await backend("/contact/messages", { method: "POST", body: { name, email, topic, message, website, consent: true, turnstile_token } });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}
