"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { type FormState, toFormState } from "@/lib/errors";
import type { Me } from "@/lib/types";

import { backend } from "../backend";
import { getSession, updateSession } from "../session";

const profileSchema = z.object({
  display_name: z.string().trim().min(1).max(60),
  name_latin: z.string().trim().max(60).default(""),
  bio: z.string().trim().max(280).default(""),
  city: z.string().trim().max(80).default(""),
  province: z.string().trim().max(2).default(""),
  arrived_year: z.union([z.literal("").transform(() => null), z.coerce.number().int().min(1950).max(2100)]).default(""),
  preferred_language: z.enum(["zh", "en"]),
  marketing_opt_in: z.enum(["on"]).optional(),
});

const avatarSchema = z.object({ avatar_preset: z.string().regex(/^peep-\d{2}$/) });

/** Switches to a cartoon avatar from the library (this also replaces an uploaded photo). */
export async function chooseAvatarAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = avatarSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { ok: false, code: "validation_error", fields: { avatar_preset: "invalid" } };
  try {
    const me = await backend<Me>("/me", { method: "PATCH", body: parsed.data });
    const session = await getSession();
    if (session) await updateSession(session.sid, { user: me });
  } catch (err) {
    return toFormState(err);
  }
  revalidatePath("/[locale]/account", "layout");
  return { ok: true };
}

export async function updateProfileAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = profileSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { ok: false, code: "validation_error" };
  try {
    const me = await backend<Me>("/me", {
      method: "PATCH",
      body: { ...parsed.data, marketing_opt_in: parsed.data.marketing_opt_in === "on" },
    });
    const session = await getSession();
    if (session) await updateSession(session.sid, { user: me });
  } catch (err) {
    return toFormState(err);
  }
  revalidatePath("/[locale]/account", "layout");
  return { ok: true };
}

export async function changePasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  try {
    await backend("/auth/password/change", {
      method: "POST",
      body: { current_password: form.get("current_password"), new_password: form.get("new_password") },
    });
  } catch (err) {
    return toFormState(err);
  }
  return { ok: true };
}
