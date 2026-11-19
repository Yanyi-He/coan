/**
 * The home page's book of the month. One entry at a time; copy (summary and why we
 * picked it) lives in messages/*.json under home.book so it stays bilingual.
 * The cover is registered in photos.json and credited on /credits.
 */
export const BOOK_OF_THE_MONTH = {
  month: "2026-11",
  cover: "book-co-intelligence",
  title: "Co-Intelligence",
  subtitle: "Living and Working with AI",
  author: "Ethan Mollick",
  year: 2024,
  /** Background behind the cover, sampled from it so the two read as one. */
  tone: ["#7a8560", "#4f5a39"] as const,
  links: {
    library: "https://tpl.bibliocommons.com/v2/search?query=co-intelligence%20mollick&searchType=smart",
    publisher: "https://www.penguinrandomhouse.com/books/741805/co-intelligence-by-ethan-mollick/",
  },
};
