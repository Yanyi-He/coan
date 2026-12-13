import type { IconName } from "@/components/ui/Icon";

/**
 * Where the Chat now assistant can send people. Step one of the assistant (docs/DESIGN.md §6) has no
 * model: quick buttons go straight to a route, and typed questions are matched against the keywords
 * below. Labels live in messages under `concierge.routes.<key>`.
 *
 * Keywords from both languages are checked whatever the interface language, so "我想找 mentor" and
 * "need a 简历 review" still match. English keywords match whole words (plus -s, -es, -ing); Chinese
 * keywords match anywhere in the text.
 */

export type RouteKey =
  | "resume"
  | "jobs"
  | "english"
  | "mentor"
  | "volunteerDays"
  | "networking"
  | "settlement"
  | "contact"
  | "interview"
  | "coding"
  | "weekly"
  | "events"
  | "forum"
  | "joinTeam"
  | "donate"
  | "shop";

export type ConciergeRoute = { key: RouteKey; href: string; icon: IconName; en: string[]; zh: string[] };

/** Table order breaks ties: a broader route listed first wins over a narrower one with the same score. */
export const ROUTES: ConciergeRoute[] = [
  {
    key: "resume",
    href: "/assistant/career",
    icon: "doc",
    en: ["resume", "cv", "cover letter", "ats"],
    zh: ["简历", "履历", "求职信"],
  },
  {
    key: "jobs",
    href: "/employment/jobs",
    icon: "briefcase",
    en: ["job", "hiring", "opening", "vacancy", "employment", "position", "career", "work"],
    zh: ["工作", "岗位", "职位", "招聘", "求职", "就业", "找工"],
  },
  {
    key: "english",
    href: "/language",
    icon: "globe",
    en: ["english", "ielts", "celpip", "clb", "speaking", "grammar", "vocabulary", "pronunciation", "accent"],
    zh: ["英语", "英文", "口语", "雅思", "思培", "语法", "单词", "词汇", "发音", "口音"],
  },
  {
    key: "mentor",
    href: "/mentorship",
    icon: "compass",
    en: ["mentor", "mentorship", "mentee", "guidance", "coach"],
    zh: ["导师", "结伴", "前辈", "指导", "带路"],
  },
  {
    key: "volunteerDays",
    href: "/events?category=volunteering",
    icon: "sprout",
    en: ["volunteer", "tree", "planting", "litter", "cleanup", "clean up", "garbage", "environment"],
    zh: ["志愿", "义工", "植树", "种树", "捡垃圾", "清理", "环保"],
  },
  {
    key: "networking",
    href: "/events?category=networking",
    icon: "users",
    en: ["network", "networking", "meetup", "meet people", "make friends", "friend", "connections", "peer"],
    zh: ["社交", "人脉", "交朋友", "认识", "同行", "聚会"],
  },
  {
    key: "settlement",
    href: "/assistant/settlement",
    icon: "pin",
    en: [
      "sin", "health card", "ohip", "bank", "housing", "rent", "tax", "pr card", "driver", "licence", "license",
      "school", "benefit", "newcomer", "settle", "settling", "landing", "immigration", "permit", "daycare",
      "childcare", "doctor", "transit", "phone plan",
    ],
    zh: [
      "落地", "社保", "医保", "健康卡", "银行", "租房", "住房", "报税", "税", "驾照", "学校", "福利", "移民",
      "枫叶卡", "签证", "工签", "看病", "家庭医生", "托儿", "交通", "手机卡",
    ],
  },
  {
    key: "contact",
    href: "/contact",
    icon: "chat",
    en: ["contact", "email", "talk to someone", "real person", "human", "staff", "complaint"],
    zh: ["联系", "客服", "邮箱", "人工", "投诉"],
  },
  {
    key: "interview",
    href: "/shop/interview-practice",
    icon: "users",
    en: ["interview", "mock interview", "behavioural", "behavioral"],
    zh: ["面试", "模拟面试"],
  },
  {
    key: "coding",
    href: "/shop/coding-partner",
    icon: "doc",
    en: ["leetcode", "coding", "algorithm", "programming", "software engineer", "developer"],
    zh: ["刷题", "编程", "算法", "力扣", "程序员"],
  },
  {
    key: "weekly",
    href: "/language/weekly",
    icon: "book",
    en: ["reading", "article", "weekly"],
    zh: ["每周一文", "阅读", "文章"],
  },
  {
    key: "events",
    href: "/events",
    icon: "calendar",
    en: ["event", "workshop", "info session", "seminar", "activity", "activities"],
    zh: ["活动", "讲座", "工作坊", "报名"],
  },
  {
    key: "forum",
    href: "/forum",
    icon: "chat",
    en: ["forum", "post", "discussion", "ask the community"],
    zh: ["论坛", "发帖", "帖子", "讨论"],
  },
  {
    key: "joinTeam",
    href: "/volunteer",
    icon: "plus",
    en: ["volunteer", "join coan", "join the team", "help coan", "contribute"],
    zh: ["加入 coan", "加入coan", "加入你们", "帮忙", "运营"],
  },
  {
    key: "donate",
    href: "/donate",
    icon: "spark",
    en: ["donate", "donation", "give"],
    zh: ["捐赠", "捐款", "捐"],
  },
  {
    key: "shop",
    href: "/shop",
    icon: "bookmark",
    en: ["points", "shop", "redeem", "reward"],
    zh: ["积分", "商城", "兑换"],
  },
];

/** The quick buttons under the greeting, in order. */
export const QUICK: RouteKey[] = [
  "resume",
  "jobs",
  "english",
  "mentor",
  "volunteerDays",
  "networking",
  "settlement",
  "contact",
];

export const routeByKey = (key: RouteKey) => ROUTES.find((r) => r.key === key)!;

/** Lower-case and drop accents, so "Résumé" and "resume" are the same word. */
const fold = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const wordPattern = new Map<string, RegExp>();
const englishHit = (text: string, keyword: string) => {
  let re = wordPattern.get(keyword);
  if (!re) {
    re = new RegExp(`(^|[^a-z0-9])${escape(fold(keyword))}(s|es|ing)?(?=$|[^a-z0-9])`);
    wordPattern.set(keyword, re);
  }
  return re.test(text);
};

/**
 * Up to `limit` routes for a typed question, best first. A route scores the total length of the
 * keywords it matched, so "mock interview" outweighs a stray "work".
 */
export function matchRoutes(question: string, limit = 3): RouteKey[] {
  const text = fold(question);
  if (!text.trim()) return [];
  const scored: { key: RouteKey; score: number; order: number }[] = [];
  ROUTES.forEach((route, order) => {
    let score = 0;
    for (const kw of route.en) if (englishHit(text, kw)) score += kw.length;
    // A Chinese character carries about as much as three Latin letters
    for (const kw of route.zh) if (text.includes(fold(kw))) score += kw.length * 3;
    if (score > 0) scored.push({ key: route.key, score, order });
  });
  return scored
    .sort((a, b) => b.score - a.score || a.order - b.order)
    .slice(0, limit)
    .map((s) => s.key);
}
