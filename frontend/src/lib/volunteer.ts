/** Open volunteer roles; keys match OPEN_ROLES in apps.volunteers.models on the backend. */
export const VOLUNTEER_ROLES = ["platform_operator", "web_developer", "video_producer", "conversation_partner"] as const;

/** Roles shown as cards on the lake band (three fit the layout); every role can be chosen in the form. */
export const CARD_ROLES = ["platform_operator", "web_developer", "video_producer"] as const;

export type VolunteerRole = (typeof VOLUNTEER_ROLES)[number];

/** Photo per role card (registered in src/content/photos.json). */
export const ROLE_PHOTOS: Record<(typeof CARD_ROLES)[number], string> = {
  platform_operator: "desk-phone-notes",
  web_developer: "laptop-code",
  video_producer: "camera-lens",
};

export const LANGUAGE_OPTIONS = ["zh", "en", "both"] as const;
export const AVAILABILITY_OPTIONS = ["lt3", "3to6", "gt6"] as const;

/** Résumé uploads: the same limits the API enforces (apps/volunteers/resume.py). */
export const RESUME_EXTENSIONS = [".pdf", ".doc", ".docx", ".rtf", ".txt"] as const;
export const RESUME_ACCEPT = RESUME_EXTENSIONS.join(",");
export const RESUME_MAX_BYTES = 5 * 1024 * 1024;
export const RESUME_TEXT_MIN = 50;

export function resumeProblem(file: { name: string; size: number }): "type" | "size" | null {
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!(RESUME_EXTENSIONS as readonly string[]).includes(ext)) return "type";
  if (file.size > RESUME_MAX_BYTES) return "size";
  return null;
}

export function isVolunteerRole(value: unknown): value is VolunteerRole {
  return typeof value === "string" && (VOLUNTEER_ROLES as readonly string[]).includes(value);
}
