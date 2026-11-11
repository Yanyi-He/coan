/** Open volunteer roles; keys match apps.volunteers.models.Role on the backend. */
export const VOLUNTEER_ROLES = [
  "visual_designer",
  "translator",
  "video_producer",
  "platform_operator",
  "web_developer",
] as const;

export type VolunteerRole = (typeof VOLUNTEER_ROLES)[number];

/** Placeholder photo per role card (replace with team photos in src/content/photos.json). */
export const ROLE_PHOTOS: Record<VolunteerRole, string> = {
  visual_designer: "toronto-dusk",
  translator: "queens-park",
  video_producer: "algonquin-sunset",
  platform_operator: "toronto-islands",
  web_developer: "chikanishing",
};

export const LANGUAGE_OPTIONS = ["zh", "en", "both"] as const;
export const AVAILABILITY_OPTIONS = ["lt3", "3to6", "gt6"] as const;

export function isVolunteerRole(value: unknown): value is VolunteerRole {
  return typeof value === "string" && (VOLUNTEER_ROLES as readonly string[]).includes(value);
}
