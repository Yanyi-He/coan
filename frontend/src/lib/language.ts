/** Types for /api/v1/language (apps.language). Field names match the backend's JSON exactly. */

export type ExpressionCategory = "idiom" | "slang" | "workplace" | "canadianism" | "culture";
export type Register = "casual" | "neutral" | "formal" | "coarse";

export interface Expression {
  id: number;
  phrase: string;
  category: ExpressionCategory;
  register: Register;
  meaning_en: string;
  meaning_zh: string;
  example_en: string;
  example_zh: string;
  origin_en: string;
  origin_zh: string;
  origin_source_name: string;
  origin_source_url: string;
  origin_certainty: "attested" | "probable" | "disputed";
}

export interface TodaysExpressions {
  date: string;
  items: Expression[];
}

export interface Bilingual {
  en: string;
  zh: string;
}

export interface ReadingMeta {
  title: string;
  source: string;
  author: string;
  url: string;
  published_at: string | null;
  license: string;
  license_url: string;
  attribution: string;
  word_count: number;
  cefr: string;
  read_minutes: number;
  topics: string[];
}

export interface Sentence {
  id: string;
  en: string;
  zh: string;
}

export interface LongSentence {
  sentence_id: string;
  chunks: { text: string; role: string; zh: string }[];
  explanation_zh: string;
  /** English explanation for the English site; older readings have none. */
  explanation_en?: string;
}

export interface VocabularyItem {
  word: string;
  lemma: string;
  pos: string;
  ipa: string;
  cefr: string;
  meaning_zh: string;
  meaning_en: string;
  sentence_id: string;
  collocations: string[];
  example: Bilingual;
}

export interface IdiomItem {
  phrase: string;
  meaning_zh: string;
  meaning_en: string;
  register: Register;
  sentence_id: string;
  note_zh: string;
}

export interface WeeklyPayload {
  meta: ReadingMeta;
  summary: Bilingual;
  paragraphs: { id: string; sentences: Sentence[] }[];
  long_sentences: LongSentence[];
  vocabulary: VocabularyItem[];
  idioms: IdiomItem[];
  ielts: {
    writing: { expression: string; function: string; example: string; zh: string }[];
    speaking: { expression: string; topic: string; example: string; zh: string }[];
  } | null;
  discussion: Bilingual[];
  quiz: { question: string; options: string[]; answer_index: number; explanation_zh: string; explanation_en?: string }[];
  background: Bilingual | null;
}

export type ReadingMode = "full_text" | "guided";

export interface WeeklyCard {
  week: string;
  mode: ReadingMode;
  title: string;
  author: string;
  url: string;
  source: string;
  meta: Partial<ReadingMeta>;
  summary: Partial<Bilingual>;
}

export interface WeeklyDetail extends WeeklyCard {
  payload: WeeklyPayload;
}

export type LatestWeekly = Record<ReadingMode, WeeklyCard | null>;

export interface SpeakingRequest {
  id: number;
  topic: string;
  level: "beginner" | "intermediate" | "advanced";
  availability: string;
  status: "requested" | "matched" | "completed" | "cancelled" | "expired";
  partner_name: string;
  scheduled_for: string | null;
  created_at: string;
}

export interface SpeakingSlots {
  week: string;
  capacity: number;
  remaining: number;
  price: number;
  mine: SpeakingRequest | null;
}
