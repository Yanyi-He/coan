/**
 * The home page's book of the month. One entry at a time; copy (summary, why we picked it,
 * edition and honours) lives in messages/*.json under home.book so it stays bilingual.
 * The cover is registered in photos.json and credited on /credits.
 *
 * Monthly update: replace this entry, the cover file and its photos.json entry, and the
 * home.book copy in both message files. Only state facts you can source (edition, awards).
 */
export const BOOK_OF_THE_MONTH = {
  month: "2026-12",
  cover: "book-empire-of-ai",
  /** Pixel size of the cover file, so the image keeps its own proportions. */
  coverSize: { width: 461, height: 700 },
  title: "Empire of AI",
  subtitle: "Dreams and Nightmares in Sam Altman's OpenAI",
  author: "Karen Hao",
  year: 2025,
  /** Background behind the cover, sampled from it (lilac to orange) so the two read as one. */
  tone: ["#8f7a99", "#b85a3c"] as const,
  publisher: {
    name: "Penguin Random House",
    url: "https://www.penguinrandomhouse.com/books/743569/empire-of-ai-by-karen-hao/",
  },
  library: "https://tpl.bibliocommons.com/v2/search?query=empire%20of%20ai%20karen%20hao&searchType=smart",
};
