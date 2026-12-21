/** API contracts — mirror the DRF serializers in backend/apps/<app>/serializers.py. */

export interface Paginated<T> {
  count?: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface UserSummary {
  id: number;
  username: string;
  display_name: string;
  avatar: string | null;
  level: string | null;
}

export interface PointsSummary {
  balance: number;
  lifetime: number;
  level: string;
  next_level_at: number | null;
}

export interface Me {
  id: number;
  username: string;
  email: string;
  display_name: string;
  /** How a Chinese nickname is spelled on the English site (pinyin unless the member changed it). */
  name_latin?: string;
  /** Uploaded photo, else the chosen cartoon avatar (/avatars/peep-NN.svg). */
  avatar: string | null;
  /** Cartoon avatar id (peep-01 … peep-24); assigned at sign-up if none was chosen. */
  avatar_preset: string;
  bio: string;
  city: string;
  province: string;
  arrived_year: number | null;
  preferred_language: "zh" | "en";
  role: "member" | "moderator" | "staff";
  is_staff: boolean;
  is_moderator: boolean;
  email_verified: boolean;
  profile_complete: boolean;
  referral_code: string;
  marketing_opt_in: boolean;
  date_joined: string;
  points: PointsSummary | null;
}

export interface PublicUser {
  id: number;
  username: string;
  display_name: string;
  avatar: string | null;
  bio: string;
  city: string;
  province: string;
  date_joined: string;
  level: string | null;
  karma: number;
  post_count: number;
  role: string;
  /** The bio shown is a machine translation. */
  machine_translated?: boolean;
}

// --- Forum ------------------------------------------------------------------
export interface Community {
  slug: string;
  name: string;
  description: string;
  rules: string;
  color: string;
  post_count: number;
}

export interface Post {
  id: number;
  community: { slug: string; name: string; color: string };
  author: UserSummary;
  kind: "text" | "link" | "question";
  title: string;
  excerpt: string;
  url: string;
  flair: string;
  /** The language the post was written in; title and excerpt are already in the reader's language. */
  language: "zh" | "en";
  machine_translated: boolean;
  score: number;
  comment_count: number;
  is_pinned: boolean;
  is_locked: boolean;
  is_solved: boolean;
  my_vote: -1 | 0 | 1;
  is_saved: boolean;
  created_at: string;
  edited_at: string | null;
}

export interface PostDetail extends Post {
  body: string;
  upvotes: number;
  downvotes: number;
  accepted_comment_id: number | null;
}

export interface CommentNode {
  id: number;
  parent_id: number | null;
  depth: number;
  author: UserSummary | null;
  body: string;
  status: "published" | "removed" | "deleted";
  language: "zh" | "en";
  /** Written in the other language and not translated yet: body is empty. */
  pending_translation?: boolean;
  machine_translated?: boolean;
  score: number;
  my_vote: -1 | 0 | 1;
  created_at: string;
  edited_at: string | null;
  children: CommentNode[];
}

// --- Events -----------------------------------------------------------------
export type EventCategory =
  | "workshop" | "info_session" | "career" | "networking" | "social" | "family" | "wellness" | "volunteering";

export interface EventSummary {
  slug: string;
  title: string;
  summary: string;
  cover: string | null;
  category: EventCategory;
  origin: "official" | "community";
  status: "published" | "cancelled" | "completed" | "removed";
  language: "zh" | "en" | "bilingual";
  starts_at: string;
  ends_at: string;
  venue_name: string;
  city: string;
  is_online: boolean;
  capacity: number;
  registered_count: number;
  spots_left: number;
  waitlist_enabled: boolean;
  price_cents: number;
  currency: string;
  organizer: UserSummary | null;
  my_status: RegistrationStatus | null;
}

export interface EventDetail extends EventSummary {
  body: string;
  address: string;
  online_url: string | null;
  contact: { name: string; email?: string; phone?: string };
  approved_at: string | null;
  can_manage: boolean;
  /** Part of the text shown here is a machine translation. */
  machine_translated: boolean;
}

export type RegistrationStatus = "confirmed" | "waitlisted" | "pending_payment" | "cancelled";

export interface Registration {
  id: number;
  event: EventSummary;
  status: RegistrationStatus;
  payment_status: string;
  waitlist_position: number | null;
  checkin_token: string | null;
  checked_in_at: string | null;
  created_at: string;
}

// --- Mentorship -------------------------------------------------------------
export interface MentorCard {
  id: number;
  user: UserSummary;
  headline: string;
  occupation: string;
  industry: string;
  city: string;
  province: string;
  years_in_canada: number;
  languages: string[];
  offers: string[];
  bio: string;
  capacity: number;
  active_matches: number;
  spots_left: number;
  is_open: boolean;
  /** Sample profile from the dev seed; shown with a "Sample" badge and can't be requested. */
  demo?: boolean;
  /** Headline, occupation or bio shown here is a machine translation. */
  machine_translated?: boolean;
  match_score?: number;
  match_breakdown?: Record<string, number>;
}

export interface MentorshipProfile {
  id: number;
  role: "mentor" | "mentee";
  headline: string;
  education: string;
  occupation: string;
  industry: string;
  immigration_status: string;
  gender: string;
  age_range: string;
  city: string;
  province: string;
  years_in_canada: number;
  languages: string[];
  offers: string[];
  needs: string[];
  bio: string;
  contact_method: string;
  contact_value: string;
  capacity: number;
  is_open: boolean;
  /** When the member agreed to be listed in the public directory; null = not listed. */
  public_consent_at: string | null;
}

/**
 * A card in the public mentorship directory (GET /mentorship/people). Only what the member
 * agreed to publish: nickname and avatar, headline, introduction, topics, occupation, city,
 * languages and years in Canada. Never contact details, age, gender, education or status.
 */
export interface PublicProfile {
  id: number | string;
  role: "mentor" | "mentee";
  user: UserSummary;
  headline: string;
  bio: string;
  /** Topics a mentor offers, or a mentee needs help with. */
  topics: string[];
  occupation: string;
  industry: string;
  city: string;
  province: string;
  languages: string[];
  years_in_canada: number;
  is_open: boolean;
  /** Mentors only; null for mentees. */
  spots_left: number | null;
  created_at: string;
  /** Sample profile: from DEMO_DATA=1 while nobody is listed, or seeded by `manage.py seed`. */
  demo?: boolean;
  /** Headline, occupation or bio shown here is a machine translation. */
  machine_translated?: boolean;
}

export interface MentorshipStats {
  mentors: number;
  open_mentors: number;
  mentees: number;
  matches: number;
}

export interface ProfileBrief {
  id: number;
  role: "mentor" | "mentee";
  user: UserSummary;
  headline: string;
  occupation: string;
  industry: string;
  city: string;
  needs: string[];
  offers: string[];
  contact_method?: string;
  contact_value?: string;
}

export interface MatchRequest {
  id: number;
  mentor: ProfileBrief;
  mentee: ProfileBrief;
  message: string;
  status: "pending" | "accepted" | "declined" | "withdrawn";
  created_at: string;
}

export interface Match {
  id: number;
  status: "active" | "completed" | "ended";
  my_role: "mentor" | "mentee";
  partner: ProfileBrief;
  started_at: string;
  ended_at: string | null;
  mentor_confirmed: boolean;
  mentee_confirmed: boolean;
}

// --- Shop -------------------------------------------------------------------
export type ProductCategory = "essentials" | "merch" | "service" | "experience" | "community_item";

export interface Product {
  slug: string;
  name: string;
  category: ProductCategory;
  fulfillment: "pickup" | "shipping" | "digital" | "booking";
  points_price: number;
  stock: number;
  in_stock: boolean;
  badge: string;
  cover: string | null;
  redeemed_count: number;
  min_level: string;
}

export interface ProductDetail extends Product {
  description: string;
  gallery: string[];
  per_user_limit: number | null;
  donated_by: UserSummary | null;
  /** Part of the text shown here is a machine translation. */
  machine_translated: boolean;
}

export interface Redemption {
  id: number;
  order_number: string;
  product: Product;
  quantity: number;
  points_spent: number;
  status: "placed" | "ready" | "fulfilled" | "cancelled";
  created_at: string;
  fulfilled_at: string | null;
}

export interface Donation {
  id: number;
  title: string;
  category: string;
  condition: string;
  value_band: "s" | "m" | "l";
  status: "submitted" | "accepted" | "received" | "rejected";
  points_awarded: number;
  photos: string[];
  created_at: string;
}

// --- Points -----------------------------------------------------------------
export interface LedgerEntry {
  id: number;
  rule_code: string;
  title: string;
  delta: number;
  balance_after: number;
  created_at: string;
}

export interface PointRule {
  code: string;
  amount: number;
  title: string;
  daily_cap: number | null;
  lifetime_cap: number | null;
}

// --- Messaging & notifications ---------------------------------------------
export interface Conversation {
  id: number;
  other: UserSummary | null;
  unread: number;
  last_body: string;
  last_message_at: string | null;
}

export interface Message {
  id: number;
  sender: number;
  body: string;
  created_at: string;
}

export interface Notification {
  id: number;
  verb: string;
  actor: UserSummary | null;
  target_type: string;
  target_id: string;
  data: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}

// --- Assistant --------------------------------------------------------------
export interface AgentSession {
  id: number;
  title: string;
  lang: "zh" | "en";
  updated_at: string;
}

export interface Citation {
  n: number;
  title: string;
  url: string;
  doc_slug: string;
}

export interface AgentTurn {
  id: number;
  query: string;
  answer: string;
  arm: string;
  citations: Citation[];
  critic: Record<string, number>;
  revised: boolean;
  rating: number | null;
}

export interface AgentInsights {
  policy: { name: string; version: number; updates: number };
  arms: Record<string, { turns: number; avg_reward: number; thumbs_up: number; thumbs_down: number }>;
  turns: number;
  ope?: { greedy_dr: number; ci95: [number, number]; logged_mean: number; ess: number; n: number };
}

// --- Home -------------------------------------------------------------------
export interface HomePayload {
  content: {
    hero_title: string;
    hero_subtitle: string;
    mission: string;
    impact: { value: string; label: string }[];
    land_acknowledgement: string;
  } | null;
  stories: { id: number; slug: string; title: string; excerpt: string; published_on: string; cover: string | null }[];
  forum: Post[];
  events: EventSummary[];
  products: Product[];
  mentorship: { mentors: number; open_mentors: number; matches: number };
  leaderboard: { user_id: number; username: string; display_name: string; avatar: string | null; points: number }[];
  stats: { members: number };
}

export interface Dashboard {
  me: Me;
  ledger: LedgerEntry[];
  registrations: Registration[];
  matches: Match[];
  orders: Redemption[];
  unread_notifications: number;
}

// ---------------------------------------------------------------------------
// Jobs (apps.jobs)
// ---------------------------------------------------------------------------
export type JobCategory = "it" | "engineering" | "business" | "admin" | "other";
export type JobRemote = "onsite" | "hybrid" | "remote" | "unknown";

export interface JobSourceRef {
  key: string;
  kind: "greenhouse" | "lever" | "ashby" | "workday" | "adzuna";
  label: string;
  /** Present for aggregator listings whose terms require a linked label (Adzuna) */
  attribution_url?: string;
}

export interface JobCard {
  id: number;
  title: string;
  /** "en" when the Chinese site shows a title that has no Chinese version yet. */
  title_lang: "en" | "zh";
  company: string;
  location: string;
  city: string;
  province: string;
  country: "CA" | "US" | "";
  remote: JobRemote;
  category: JobCategory;
  employment_type: string;
  posted_at: string | null;
  url: string;
  source: JobSourceRef;
}

export interface JobDetail extends JobCard {
  description_excerpt: string;
}

export interface JobSummary {
  updated_at: string | null;
  total: number;
  categories: { key: JobCategory; count: number; latest: JobCard[] }[];
}

export const JOB_CATEGORIES: JobCategory[] = ["it", "engineering", "business", "admin", "other"];
