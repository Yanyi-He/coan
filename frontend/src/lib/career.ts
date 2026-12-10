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
  resume?: { bullets: Record<string, string>; hidden_chars: number; truncated: boolean };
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
}

export interface ReviewDetail extends ReviewSummary {
  awaiting: { reason?: string; fit?: ReviewReport["fit"] };
  finished_at: string | null;
  stages: { name: (typeof STAGES)[number]; done: boolean }[];
  progress: { reviewers_done: string[]; hidden_text: boolean };
  result: ReviewReport;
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
