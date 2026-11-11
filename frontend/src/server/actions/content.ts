"use server";

import { revalidatePath } from "next/cache";
import { getLocale } from "next-intl/server";
import { z } from "zod";

import { redirect } from "@/i18n/navigation";
import { type FormState, toFormState } from "@/lib/errors";

import { backend } from "../backend";

const postSchema = z.object({
  community: z.string().min(1),
  kind: z.enum(["text", "question", "link"]),
  title: z.string().trim().min(4).max(200),
  body: z.string().max(40_000).default(""),
  url: z.string().trim().url().or(z.literal("")).default(""),
  flair: z.string().trim().max(32).default(""),
});

export async function createPostAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = postSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  let id: number;
  try {
    ({ id } = await backend<{ id: number }>("/forum/posts", { method: "POST", body: parsed.data }));
  } catch (err) {
    return toFormState(err);
  }
  revalidatePath("/[locale]/forum", "layout");
  redirect({ href: `/forum/p/${id}`, locale: await getLocale() });
  return { ok: true };
}

const i18nText = z.string().trim().max(5000);
const eventSchema = z.object({
  title_zh: i18nText.max(200),
  title_en: i18nText.max(200),
  summary_zh: i18nText.max(300),
  summary_en: i18nText.max(300),
  body_zh: i18nText.default(""),
  body_en: i18nText.default(""),
  category: z.string(),
  language: z.enum(["zh", "en", "bilingual"]),
  starts_at: z.string().min(1),
  ends_at: z.string().min(1),
  is_online: z.enum(["on"]).optional(),
  online_url: z.string().trim().default(""),
  venue_name: z.string().trim().max(120).default(""),
  address: z.string().trim().max(255).default(""),
  city: z.string().trim().max(80).default(""),
  capacity: z.coerce.number().int().min(1).max(2000),
  price: z.coerce.number().min(0).max(1000).default(0),
  contact_name: z.string().trim().min(1).max(80),
  contact_email: z.string().trim().email().or(z.literal("")).default(""),
  contact_phone: z.string().trim().max(30).default(""),
});

/** datetime-local values are wall-clock Toronto time; send them with the right offset. */
function torontoIso(local: string): string {
  const guess = new Date(`${local}:00Z`);
  const tz = new Intl.DateTimeFormat("en-US", { timeZone: "America/Toronto", timeZoneName: "shortOffset" })
    .formatToParts(guess)
    .find((p) => p.type === "timeZoneName")?.value ?? "GMT-5";
  const m = /GMT([+-]\d+)(?::(\d+))?/.exec(tz);
  const hours = m ? Number(m[1]) : -5;
  const sign = hours < 0 ? "-" : "+";
  const offset = `${sign}${String(Math.abs(hours)).padStart(2, "0")}:${m?.[2] ?? "00"}`;
  return `${local}:00${offset}`;
}

export async function createEventAction(_prev: FormState, form: FormData): Promise<FormState> {
  const parsed = eventSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) {
    const fields: Record<string, string> = {};
    for (const issue of parsed.error.issues) fields[String(issue.path[0])] = issue.code;
    return { ok: false, code: "validation_error", fields };
  }
  const d = parsed.data;
  if (!d.title_zh && !d.title_en) return { ok: false, code: "validation_error", fields: { title_zh: "required" } };
  let slug: string;
  try {
    ({ slug } = await backend<{ slug: string }>("/events", {
      method: "POST",
      body: {
        title: { zh: d.title_zh, en: d.title_en },
        summary: { zh: d.summary_zh, en: d.summary_en },
        body: { zh: d.body_zh, en: d.body_en },
        category: d.category,
        language: d.language,
        starts_at: torontoIso(d.starts_at),
        ends_at: torontoIso(d.ends_at),
        is_online: d.is_online === "on",
        online_url: d.online_url,
        venue_name: d.venue_name,
        address: d.address,
        city: d.city,
        capacity: d.capacity,
        price_cents: Math.round(d.price * 100),
        contact_name: d.contact_name,
        contact_email: d.contact_email,
        contact_phone: d.contact_phone,
      },
    }));
  } catch (err) {
    return toFormState(err);
  }
  redirect({ href: `/events/${slug}?created=1`, locale: await getLocale() });
  return { ok: true };
}
