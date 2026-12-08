import type { LocaleText } from "./resources";

/**
 * Stories written by COAN and kept in the repository (stories from the CMS are listed next to
 * them). Photos are registered in photos.json and credited on /credits; captions describe the
 * scene and never suggest the people shown are the people in the story.
 */
export interface StaticStory {
  slug: string;
  publishedOn: string;
  cover: string;
  title: LocaleText;
  excerpt: LocaleText;
  sections: { heading: LocaleText; paragraphs: LocaleText[]; photo?: string }[];
  /** Shown at the end: how the story was written. */
  note: LocaleText;
}

export const STATIC_STORIES: StaticStory[] = [
  {
    slug: "amy-and-mary",
    publishedOn: "2026-12-08",
    cover: "story-dinner",
    title: { en: "A seat at Mary's table", zh: "Mary 家的餐桌" },
    excerpt: {
      en: "Amy arrived in Toronto with little English and no one to call. A neighbour's Sunday dinners, a weekend café shift and a standing Saturday grocery run helped her build a life here.",
      zh: "Amy 刚到多伦多时英语不好，也没有可以打电话的人。一顿顿周日晚饭、一份周末咖啡店的兼职和每周六的买菜车，陪她在这里站稳了脚跟。",
    },
    sections: [
      {
        heading: { en: "The first winter", zh: "第一个冬天" },
        paragraphs: [
          {
            en: "Amy landed at Pearson in February with two suitcases and a basement room she had rented online. She could read English well enough, but at the bank and the pharmacy people spoke fast, and she often nodded without understanding. The hardest part was the quiet: after the first errands were done, whole weekends went by without a conversation.",
            zh: "Amy 是二月份落地皮尔逊机场的，带着两个箱子，住进网上租好的一间地下室。英文她看得懂，可在银行和药店，对方一说快她就跟不上，常常是点着头其实没听明白。最难熬的是安静：头几件手续办完以后，整个周末可以一句话都不说。",
          },
          {
            en: "She met Mary at a neighbourhood newcomer meetup at the library. Mary had come to Canada herself fifteen years earlier, and she remembered that feeling.",
            zh: "她是在社区图书馆的新移民聚会上认识 Mary 的。Mary 十五年前也是新移民，那种感觉她记得。",
          },
        ],
      },
      {
        heading: { en: "Sunday dinners", zh: "周日的晚饭" },
        photo: "story-dinner",
        paragraphs: [
          {
            en: "Before they said goodbye, Mary asked Amy over for Sunday dinner. There were a few neighbours and old friends at the table, and nobody minded when Amy searched for words. She learned how small talk works here: the weather, the weekend, the Leafs. Within a month she had a group chat with three of the guests and a standing invitation every few Sundays.",
            zh: "分别前，Mary 请 Amy 周日去家里吃饭。桌上有几位邻居和老朋友，Amy 想词想半天，也没人介意。她在饭桌上学会了这里的寒暄：聊天气、聊周末、聊枫叶队。一个月后，她和其中三位客人有了自己的群聊，隔几个周日就会被叫去吃饭。",
          },
        ],
      },
      {
        heading: { en: "A shift at the café", zh: "咖啡店的班" },
        photo: "story-cafe",
        paragraphs: [
          {
            en: "Money was tight while Amy looked for work in her field. One evening Mary mentioned that a friend who runs a café nearby needed weekend help, and she introduced them. The pay covered groceries and part of the rent. It also meant two days a week of real English: taking orders, explaining the menu, learning that a double-double means two creams and two sugars.",
            zh: "在找专业对口的工作期间，Amy 手头很紧。有天晚上 Mary 说起，附近开咖啡店的朋友周末缺人，就介绍她们认识了。这份兼职够付菜钱和一部分房租，也让 Amy 每周有两天在说真正的英语：点单、介绍菜单，还学会了 double-double 是加两份奶油、两份糖。",
          },
        ],
      },
      {
        heading: { en: "Saturday grocery runs", zh: "每周六的买菜车" },
        photo: "story-grocery",
        paragraphs: [
          {
            en: "Amy didn't have a car, and carrying a week of groceries home on the bus in January is hard. So every Saturday morning Mary picked her up, and they went to the supermarket together. Mary never let her pay for gas. On the drive she showed Amy how to read the weekly flyers and which stores price-match.",
            zh: "Amy 没有车，一月份拎着一周的菜坐公交回家很辛苦。于是每个周六上午，Mary 都来接她一起去超市，从来不让她分油钱。路上，Mary 教她看每周的折扣传单，告诉她哪些超市可以比价。",
          },
        ],
      },
      {
        heading: { en: "Holidays together", zh: "一起过节" },
        photo: "story-holiday",
        paragraphs: [
          {
            en: "At Thanksgiving, Mary's table had turkey, stuffing and a plate of dumplings Amy had made that morning. Amy came back for Christmas and again for Lunar New Year, when she cooked for everyone. Holidays stopped being the days she dreaded most.",
            zh: "感恩节那天，Mary 家的餐桌上有火鸡、填料，还有一盘 Amy 早上包好的饺子。圣诞节 Amy 又来了；到了农历新年，换她下厨请大家吃饭。节日不再是她最怕过的日子。",
          },
        ],
      },
      {
        heading: { en: "A year later", zh: "一年以后" },
        photo: "toronto-financial-district",
        paragraphs: [
          {
            en: "After a year of Sunday dinners and café shifts, Amy went to interviews with more confidence. In the autumn she started a job at a bank, helping customers at a branch. She has moved into an apartment of her own, and she has bought a used car.",
            zh: "一年的周日晚饭和咖啡店的班下来，Amy 去面试时心里有底多了。秋天，她在一家银行的分行找到了工作，负责接待客户。她搬进了自己租的公寓，也买了一辆二手车。",
          },
          {
            en: "On Saturday mornings now, she drives to a building a few streets away and picks up a woman who arrived last month.",
            zh: "现在每个周六上午，她会开车到隔几条街的一栋楼下，接上一位上个月刚到的新移民，一起去买菜。",
          },
        ],
      },
    ],
    note: {
      en: "This story is a composite based on experiences common among newcomers. Amy and Mary are not real people, and the photos are stock images that do not show them.",
      zh: "这个故事根据新移民常见的经历写成，Amy 和 Mary 不是真实人物，配图为图库照片，并非故事中的人。",
    },
  },
];

export function getStaticStory(slug: string): StaticStory | undefined {
  return STATIC_STORIES.find((s) => s.slug === slug);
}
