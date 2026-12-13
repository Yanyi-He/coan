"use server";

import { z } from "zod";

import { type FormState, toFormState } from "@/lib/errors";
import {
  AVAILABILITY_OPTIONS,
  LANGUAGE_OPTIONS,
  RESUME_TEXT_MIN,
  VOLUNTEER_ROLES,
  resumeProblem,
} from "@/lib/volunteer";

import { backend } from "../backend";

const schema = z.object({
  name: z.string().trim().min(2).max(80),
  email: z.string().trim().email().max(254),
  phone: z
    .string()
    .trim()
    .max(32)
    .regex(/^$|^[0-9+\-(). ]{7,}$/)
    .default(""),
  roles: z.array(z.enum(VOLUNTEER_ROLES)).min(1).max(VOLUNTEER_ROLES.length),
  languages: z.enum(LANGUAGE_OPTIONS),
  availability: z.enum(AVAILABILITY_OPTIONS),
  city: z.string().trim().max(80).default(""),
  portfolio_url: z.string().trim().url().max(200).or(z.literal("")).default(""),
  consent: z.literal("on"),
  turnstile_token: z.string().max(2048).optional(),
});

/** Validates on the server first (same rules as the API), then forwards to Django as multipart. */
export async function applyVolunteerAction(_prev: FormState, form: FormData): Promise<FormState> {
  // The résumé fields are checked separately below; zod sees only the text fields.
  const fieldsOnly = Object.fromEntries([...form.entries()].filter(([k]) => !k.startsWith("resume")));
  const parsed = schema.safeParse({ ...fieldsOnly, roles: form.getAll("roles") });
  const fields: Record<string, string> = {};
  if (!parsed.success) {
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
  }

  const mode = form.get("resume_mode") === "text" ? "text" : "file";
  const file = form.get("resume");
  const text = String(form.get("resume_text") ?? "").trim();
  const hasFile = file instanceof File && file.size > 0;
  if (mode === "file" && (!hasFile || resumeProblem(file))) fields.resume = "resume";
  if (mode === "text" && (text.length < RESUME_TEXT_MIN || text.length > 10000)) fields.resume = "resume";

  if (!parsed.success || Object.keys(fields).length) return { ok: false, code: "validation_error", fields };

  const body = new FormData();
  for (const [key, value] of Object.entries(parsed.data)) {
    if (key === "roles" || key === "consent" || value === undefined) continue;
    body.append(key, String(value));
  }
  for (const role of parsed.data.roles) body.append("roles", role);
  body.append("consent", "true");
  if (mode === "file" && hasFile) body.append("resume", file, file.name);
  else body.append("resume_text", text);

  try {
    await backend("/volunteers/applications", { method: "POST", body });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}
