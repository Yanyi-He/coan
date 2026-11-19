/** Contact form topics and limits; keys and limits match apps.contact on the backend. */
export const CONTACT_TOPICS = ["general", "employment", "language", "volunteer", "partnership", "media", "other"] as const;

export type ContactTopic = (typeof CONTACT_TOPICS)[number];

export const CONTACT_MESSAGE_MIN = 10;
export const CONTACT_MESSAGE_MAX = 4000;

export function isContactTopic(value: unknown): value is ContactTopic {
  return typeof value === "string" && (CONTACT_TOPICS as readonly string[]).includes(value);
}
