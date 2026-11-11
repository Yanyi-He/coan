"use server";

import { z } from "zod";

import { type FormState, toFormState } from "@/lib/errors";
import { AVAILABILITY_OPTIONS, LANGUAGE_OPTIONS, VOLUNTEER_ROLES } from "@/lib/volunteer";

import { backend } from "../backend";

const schema = z.object({
  name: z.string().trim().min(2).max(80),
  email: z.string().trim().email().max(254),
  roles: z.array(z.enum(VOLUNTEER_ROLES)).min(1).max(VOLUNTEER_ROLES.length),
  languages: z.enum(LANGUAGE_OPTIONS),
  availability: z.enum(AVAILABILITY_OPTIONS),
  city: z.string().trim().max(80).default(""),
  portfolio_url: z.string().trim().url().max(200).or(z.literal("")).default(""),
  message: z.string().trim().min(20).max(2000),
  consent: z.literal("on"),
});

/** Validates on the server first (same rules as the API), then forwards to Django. */
export async function applyVolunteerAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = schema.safeParse({ ...Object.fromEntries(form), roles: form.getAll("roles") });
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  try {
    await backend("/volunteers/applications", { method: "POST", body: { ...parsed.data, consent: true } });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}
