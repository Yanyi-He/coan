/** Vocabularies shared with backend/apps/mentorship/models.py. */
export const TOPICS = [
  "resume", "interview", "job_search", "networking", "career_change", "credential_recognition",
  "immigration_pathway", "housing", "banking_credit", "tax", "education", "school_for_kids",
  "language", "driving", "healthcare", "entrepreneurship", "mental_wellbeing", "daily_life",
] as const;

export const EDUCATION = ["high_school", "college", "bachelor", "master", "doctorate", "other"] as const;
export const STATUSES = [
  "permanent_resident", "citizen", "work_permit", "study_permit", "visitor", "protected_person", "other", "undisclosed",
] as const;
export const GENDERS = ["female", "male", "non_binary", "undisclosed"] as const;
export const AGE_RANGES = ["18_24", "25_34", "35_44", "45_54", "55_plus", "undisclosed"] as const;
export const CONTACT_METHODS = ["wechat", "whatsapp", "phone", "instagram", "email", "other"] as const;
export const LANGUAGES = ["zh", "en", "yue", "fr"] as const;
export const INDUSTRIES = [
  "tech", "finance", "healthcare", "engineering", "education", "business", "legal", "trades", "arts",
  "public_service", "research", "hospitality", "student", "other",
] as const;
