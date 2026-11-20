/**
 * Language page content that isn't copy: photos and outside links (each opened and checked on
 * 2026-11-19; see docs/CONTENT-SOURCES.md).
 *
 * Photos are stand-ins from the existing registry until the chosen ones (language-hero,
 * language-speaking, language-closing in docs/PHOTO-CANDIDATES-2026-11.md) are registered.
 */
export const LANGUAGE_PHOTOS = {
  hero: "notebook-coffee",
  speaking: "desk-phone-notes",
  closing: "algonquin-autumn-lake",
} as const;

/** 词光 Word Atlas: app code MIT, word data CC BY 4.0 (Word Atlas contributors). */
export const WORD_ATLAS_URL = "https://0xlei.tech/words/";
export const WORD_ATLAS_REPO = "https://github.com/designfuchen/word-atlas";

export const CLASS_LINKS = [
  {
    key: "linc",
    href: "https://www.canada.ca/en/immigration-refugees-citizenship/services/settle-canada/language-skills/classes.html",
  },
  { key: "clb", href: "https://www.clb-osa.ca/" },
] as const;

/** Test names are proper nouns and stay untranslated. */
export const TEST_LINKS = [
  { name: "IELTS", href: "https://ielts.org/" },
  { name: "CELPIP", href: "https://www.celpip.ca/" },
  { name: "TEF Canada", href: "https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/presentation/" },
] as const;
