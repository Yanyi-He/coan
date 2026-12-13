"use server";

import { getLocale } from "next-intl/server";
import { z } from "zod";

import { redirect } from "@/i18n/navigation";
import { type FormState, toFormState } from "@/lib/errors";
import type { Me } from "@/lib/types";

import { backend } from "../backend";
import { createSession, destroySession } from "../session";

interface TokenPair {
  access: string;
  refresh: string;
  user: Me;
}

/** Only allow same-site relative redirects after login. */
function safeNext(value: FormDataEntryValue | null): string {
  const next = typeof value === "string" ? value : "";
  return next.startsWith("/") && !next.startsWith("//") ? next : "/account";
}

const loginSchema = z.object({
  username: z.string().trim().min(1).max(254),
  password: z.string().min(1).max(128),
  // Only sent once the API asks for a check (after repeated failures)
  turnstile_token: z.string().max(2048).optional(),
});

export async function loginAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = loginSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { ok: false, code: "validation_error" };
  let tokens: TokenPair;
  try {
    tokens = await backend<TokenPair>("/auth/login", { method: "POST", body: parsed.data, auth: false });
  } catch (err) {
    const state = toFormState(err);
    return state.code === "no_active_account" || state.code === "authentication_failed"
      ? { ok: false, code: "invalid_credentials" }
      : state;
  }
  await createSession(tokens);
  // Stay in the language the member is browsing in; preferred_language only chooses the email language
  redirect({ href: safeNext(form.get("next")), locale: await getLocale() });
  return { ok: true };
}

const registerSchema = z.object({
  email: z.string().trim().email(),
  username: z.string().trim().regex(/^[A-Za-z0-9_]{3,30}$/),
  display_name: z.string().trim().max(60).optional(),
  // Cartoon avatar from public/avatars; when skipped the backend assigns one
  avatar_preset: z.string().regex(/^peep-\d{2}$/).optional(),
  password: z.string().min(10).max(128),
  preferred_language: z.enum(["zh", "en"]),
  referral_code: z.string().trim().max(12).optional(),
  accept_terms: z.literal("on"),
  turnstile_token: z.string().max(2048).optional(),
});

export async function registerAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = registerSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  let tokens: TokenPair;
  try {
    tokens = await backend<TokenPair>("/auth/register", {
      method: "POST",
      auth: false,
      body: { ...parsed.data, accept_terms: true },
    });
  } catch (err) {
    return toFormState(err);
  }
  await createSession(tokens);
  redirect({ href: "/account?welcome=1", locale: await getLocale() });
  return { ok: true };
}

export async function logoutAction(): Promise<void> {
  const session = await destroySession();
  if (session) {
    await backend("/auth/logout", { method: "POST", body: { refresh: session.refresh }, auth: false }).catch(
      () => undefined,
    );
  }
  redirect({ href: "/", locale: await getLocale() });
}

export async function forgotPasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  const email = z.string().trim().email().safeParse(form.get("email"));
  if (!email.success) return { ok: false, code: "validation_error", fields: { email: "invalid" } };
  try {
    await backend("/auth/password/reset", { method: "POST", body: { email: email.data }, auth: false });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}

export async function resetPasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  try {
    await backend("/auth/password/reset/confirm", {
      method: "POST",
      auth: false,
      body: { uid: form.get("uid"), token: form.get("token"), password: form.get("password") },
    });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}

export async function resendVerificationAction(): Promise<FormState> {
  try {
    await backend("/auth/verify-email/resend", { method: "POST" });
    return { ok: true };
  } catch (err) {
    return toFormState(err);
  }
}
