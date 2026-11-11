import type { LocaleText } from "./resources";

export const TREE_EVENT_SLUG = "planting-for-the-rouge-2026";
export const TREE_EVENT = {
  slug: TREE_EVENT_SLUG,
  date: "2026-10-18",
  organizer: "10,000 Trees for the Rouge",
  organizerUrl: "https://www.10000trees.com/",
  title: { en: "A Sunday spent putting down roots", zh: "这个周日，我们一起种下了树" } satisfies LocaleText,
  summary: { en: "On 18 October, we joined a 10,000 Trees planting day. A few hours outside, a little work together, and something left growing in the neighbourhood.", zh: "10 月 18 日，我们参加了 10,000 Trees 的植树活动。一起在户外干几个小时的活，也给这片社区留下一点会慢慢长大的东西。" } satisfies LocaleText,
  paragraphs: [
    { en: "Some of us had planted before; others were picking up a shovel for the first time. We worked alongside the volunteers, setting the young plants in place and filling the soil back around them.", zh: "有人以前种过树，也有人第一次拿起铁锹。跟着现场志愿者的安排，扶好树苗，回填泥土，再把周围收拾妥当。事情不复杂，认真做下来，也很有成就感。" },
    { en: "There was time to talk while we worked. For newcomers and long-time neighbours, it was an easy way to meet without needing an introduction or a perfectly prepared conversation.", zh: "干活的时候，话也慢慢多了。不用准备自我介绍，和新认识的邻居一边做事一边聊，反而容易熟悉起来。" },
    { en: "We want to keep a planting day in the calendar each year: bring new friends, lend a hand and help care for the places we now call home. Future dates will be shared once the organiser announces them.", zh: "我们想把植树留在每一年的日历上：带上新朋友，出一份力，照顾好我们正在生活的地方。下一次的日期，会在主办方公布安排后分享。" },
  ] satisfies LocaleText[],
  photos: [
    { src: "/images/community/planting-2026-panorama.jpg", alt: { en: "Volunteers working among young trees on the 2026 planting day", zh: "2026 年植树活动中，志愿者在新栽树木之间忙碌" } },
    { src: "/images/community/planting-2026-hands.jpg", alt: { en: "Volunteers placing soil around a young tree", zh: "志愿者一起为树苗回填泥土" } },
    { src: "/images/community/planting-2026-team.jpg", alt: { en: "Members and volunteers together at the planting site", zh: "成员与现场志愿者在植树地点合影" } },
  ],
};
