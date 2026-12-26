/** Résumé review panel: API shapes (apps/career) and limits shared by the form and the report. */

export const CAREER_UPLOAD_MAX_BYTES = 5 * 1024 * 1024;
export const CAREER_EXTENSIONS = [".pdf", ".docx"] as const;
export const JD_MIN = 200;
export const JD_MAX = 12000;
export const STAGES = ["intake", "analyze_jd", "gap", "fit", "panel", "chair"] as const;
export const REVIEWERS = ["hr", "hm", "coach", "peer"] as const;

export type ReviewStatus = "queued" | "running" | "awaiting_user" | "succeeded" | "failed";
export type FitVerdict = "fit" | "stretch" | "far";
export type Bucket = "has" | "partial" | "gap";

export interface ReviewSummary {
  id: string;
  status: ReviewStatus;
  /** "tailor" once the member asked for a rewritten version */
  phase: "review" | "tailor";
  job_title: string;
  job: number | null;
  fit: FitVerdict | null;
  is_sample: boolean;
  error_code: string;
  created_at: string;
  expires_at: string;
  /** The interface language the review was written in. */
  lang: string;
}

export interface PanelScore { dimension: string; value: number; spread: number; rationale: string; refs: string[] }
export interface Finding { id: string; severity: "high" | "medium" | "low"; target: string; issue: string; suggestion: string; evidence_quote: string }
export interface Review { role: string; scores: PanelScore[]; findings: Finding[]; would_interview: "yes" | "maybe" | "no" | null; runs: number }

export interface ReviewReport {
  resume?: { bullets: Record<string, string>; hidden_chars: number; truncated: boolean; personal?: string[] };
  job?: {
    title: string;
    family: string;
    requirements: { id: string; kind: "must" | "nice"; text: string; quote: string; keywords: string[]; bucket: Bucket | null; support: string[] }[];
  };
  fit?: { verdict: FitVerdict; must_covered: number; must_total: number; missing_must: string[] };
  panel?: {
    reviews: Review[];
    ats: {
      keyword_match: number | null;
      skills_coverage: number | null;
      title_match: number | null;
      section_completeness: number | null;
      date_consistency: number | null;
      overall: number;
      missing_keywords: string[];
    };
    writing: { findings: { path: string; rule: string; level: "hard" | "soft"; excerpt: string }[]; score: number };
    disagreements: { role: string; dimension: string; spread: number }[];
  };
  plan?: {
    summary: string;
    items: { id: string; priority: number; target: string; action: string; rationale: string; finding_ids: string[] }[];
    attest_requests: { id: string; requirement_id: string; keyword: string; question: string }[];
    metric_requests: { id: string; target: string; question: string }[];
  };
  tailored?: Tailored;
  final?: FinalResume;
}

export type FlagKind =
  | "protected" | "new_number" | "new_entity" | "new_skill" | "unsupported_claim" | "lost_fact" | "placement" | "writing";
export type Verdict = "advance" | "maybe" | "reject";

export interface Change {
  id: string;
  path: string;
  original: string;
  revised: string;
  reason: string;
  /** Confirmed skills this line now names */
  keywords: string[];
  source: "model" | "code";
}

export interface Tailored {
  changes: Change[];
  dropped: { path: string; original: string; revised: string; kind: FlagKind; detail: string }[];
  hidden: string[];
  title_changes: { path: string; original: string; revised: string }[];
  audits: { role: "hr" | "hm"; verdict: Verdict; summary: string; would_probe: string[] }[];
  ats_before: number;
  ats_after: number;
  unplaced_keywords: string[];
  questions: { id: string; target: string; question: string }[];
  /** Entry path → its heading, to show each change under its job */
  entries: Record<string, string>;
}

export type DecisionAction = "accept" | "reject" | "edit";
export interface ChangeDecision { change_id: string; action: DecisionAction; text?: string }

export interface FinalResume {
  decisions: { changes: ChangeDecision[]; restored: string[] };
  texts: Record<string, string>;
  hidden: string[];
  accepted: number;
  edited: number;
  rejected: number;
  warnings: { change_id: string; kind: FlagKind; detail: string }[];
  ats: { overall: number };
  pages: number;
}

export interface Tailoring {
  available: boolean;
  can_decide: boolean;
  ready: boolean;
  selected: boolean;
  rounds_done: number;
  max_rounds: number;
  /** The member's own contact details, for the export form only */
  header?: { name: string; lines: string[] };
}

export interface Fact {
  id: number;
  kind: "skill" | "metric";
  keyword: string;
  question: string;
  about: string;
  text: string;
  source: "answer" | "edit";
}

export interface ReviewDetail extends ReviewSummary {
  awaiting: { reason?: string; fit?: ReviewReport["fit"] };
  finished_at: string | null;
  stages: { name: (typeof STAGES)[number]; done: boolean }[];
  progress: { reviewers_done: string[]; hidden_text: boolean };
  result: ReviewReport;
  tailoring: Tailoring;
  rating: number | null;
}

/** "experience[1].entries[0].bullets[2]" → "experience[1].entries[0]" */
export function entryOf(path: string): string {
  return path.replace(/\.bullets\[\d+\]$/, "");
}

export function isActive(status: ReviewStatus): boolean {
  return status === "queued" || status === "running";
}

export function uploadProblem(file: File): "type" | "size" | null {
  const name = file.name.toLowerCase();
  if (!CAREER_EXTENSIONS.some((ext) => name.endsWith(ext))) return "type";
  if (file.size > CAREER_UPLOAD_MAX_BYTES) return "size";
  return null;
}
