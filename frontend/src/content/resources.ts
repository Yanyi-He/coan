export type LocaleText = { en: string; zh: string };
export const text = (value: LocaleText, locale: string) => locale === "zh" ? value.zh : value.en;

export interface Guide {
  slug: string;
  topic: "settling" | "employment" | "housing" | "family" | "language" | "health";
  title: LocaleText;
  summary: LocaleText;
  sections: { title: LocaleText; body: LocaleText }[];
  steps: LocaleText[];
  source: string;
  scope: LocaleText;
}

/** Original short reading guides. Source articles remain with their publishers. */
export const GUIDES: Guide[] = [
  {
    slug: "your-first-week", topic: "settling",
    title: { en: "Your first week, one thing at a time", zh: "刚落地的第一周，一件件来" },
    summary: { en: "A short list to help you get your bearings, without trying to do everything on day one.", zh: "先安顿下来，再把证件、住处和身边的资源一件件理顺。" },
    sections: [{ title: { en: "Start with what you need today", zh: "从今天最需要的事开始" }, body: { en: "Keep your arrival documents together, arrange a reliable way to receive messages and find out how to get around your neighbourhood. A local settlement worker can help you decide which appointments to make next.", zh: "把入境和身份证件放在一起，先解决接收消息、出门和临时住处的问题。接下来要办哪些手续，可以找当地安置服务人员一起排顺序。" } }],
    steps: [{ en: "Save the contact details for a nearby settlement agency.", zh: "存下附近安置服务机构的联系方式。" }, { en: "Keep a list of questions and appointments in one place.", zh: "把问题和预约记在同一个地方。" }, { en: "Ask a neighbour or mentor about everyday routines.", zh: "找邻居或导师聊聊日常生活。" }],
    source: "https://settlement.org/firstdays/", scope: { en: "Ontario starting points; check local services elsewhere", zh: "安省入门资源；其他地区请核对当地服务" },
  },
  {
    slug: "find-settlement-support", topic: "settling",
    title: { en: "Find someone who knows the local system", zh: "找到熟悉本地办事流程的人" },
    summary: { en: "Settlement agencies can help you find the right service and prepare for your next appointment.", zh: "不知道该找谁时，安置服务机构往往是很好的第一站。" },
    sections: [{ title: { en: "You can ask for help", zh: "不用每件事都自己摸索" }, body: { en: "Support may include language classes, forms, school registration and employment referrals. Ask the agency which services you can use, whether your language is available and whether you need an appointment.", zh: "安置服务可能包括语言课程、表格协助、入学和求职转介。去之前先问清楚服务资格、能使用的语言，以及是否需要预约。" } }],
    steps: [{ en: "Search by your town and the kind of help you need.", zh: "按所在城市和需要的帮助搜索。" }, { en: "Confirm eligibility directly with the provider.", zh: "向服务机构确认适用条件。" }, { en: "Bring your questions to the first meeting.", zh: "第一次见面时带上自己的问题清单。" }],
    source: "https://settlement.org/ontario/immigration-citizenship/landing-and-leaving/living-in-ontario/what-are-settlement-services/", scope: { en: "Ontario", zh: "安大略省" },
  },
  {
    slug: "a-resume-that-fits", topic: "employment",
    title: { en: "Make your résumé fit the role", zh: "让简历对得上这份工作" },
    summary: { en: "Help the reader see your relevant work, the decisions you made and what changed because of it.", zh: "让招聘的人看清楚：你做过什么，解决了什么问题，和这个岗位有什么关系。" },
    sections: [{ title: { en: "Begin with a real job posting", zh: "从一份真实的招聘要求开始" }, body: { en: "Choose the experience that answers the employer's requirements. Use concrete examples and an easy-to-scan layout. Include relevant volunteer work. Personal details such as a photograph, age and marital status do not belong in a Canadian résumé.", zh: "先选出能回应岗位要求的经历，写清具体行动和结果，让版面容易扫读。相关志愿经历也可以写进去。加拿大简历通常不放照片、年龄和婚姻状况。" } }],
    steps: [{ en: "Compare your draft with the requirements of one role.", zh: "拿一份目标岗位要求，对照修改初稿。" }, { en: "Check dates, contact details and every claim.", zh: "核对日期、联系方式和每一句经历。" }, { en: "Ask a mentor to review clarity and relevance.", zh: "找导师帮你看表达是否清楚、经历是否相关。" }],
    source: "https://settlement.org/ontario/employment/find-a-job/resume/how-do-i-create-a-canadian-style-resume/", scope: { en: "Canada", zh: "加拿大" },
  },
  {
    slug: "where-to-look-for-work", topic: "employment",
    title: { en: "Build a small, useful job-search routine", zh: "把找工作变成可坚持的小习惯" },
    summary: { en: "Combine job boards, employer websites and conversations with people in your field.", zh: "招聘网站、公司官网和同行交流，三条线一起走。" },
    sections: [{ title: { en: "Keep track of the source", zh: "记住信息从哪里来" }, body: { en: "Use Job Bank and established job boards to discover openings, then check the employer's own careers page. Keep the original link and application date. Local employment agencies can also help with applications and introductions.", zh: "可以先用 Job Bank 等招聘平台发现机会，再到雇主官网核对。保留原始链接和投递日期；当地就业服务机构也能协助准备申请、认识行业里的人。" } }],
    steps: [{ en: "Set alerts for a few relevant titles and locations.", zh: "为相关岗位名称和地区设置提醒。" }, { en: "Keep one application tracker.", zh: "用一张表记录投递和跟进。" }, { en: "Share useful opportunities in the careers forum.", zh: "把值得看的机会分享到就业论坛。" }],
    source: "https://settlement.org/ontario/employment/find-a-job/job-listings/where-can-i-find-general-job-listing-websites/", scope: { en: "Canada and Ontario", zh: "加拿大及安省" },
  },
  {
    slug: "renting-with-confidence", topic: "housing",
    title: { en: "Before you sign a rental agreement", zh: "签租约前，把问题问清楚" },
    summary: { en: "Keep the details in writing and use tenant information for the province where you live.", zh: "把租金、费用和约定留在纸面上，并查看所在省的租客资源。" },
    sections: [{ title: { en: "Local rules matter", zh: "先看当地的规定" }, body: { en: "Rental rules vary by province and by the home itself. Save the listing, agreement and any notices. For a question about a rent increase, start with a local tenant service and the original provincial guidance linked by Settlement.Org.", zh: "各省、不同房屋适用的规则可能不同。保留房源、租约和通知。遇到涨租等具体问题，先找本地租客服务，并查看 Settlement.Org 指向的省级原始资料。" } }],
    steps: [{ en: "Ask which bills are included.", zh: "问清哪些费用已经包含。" }, { en: "Read the agreement before paying or signing.", zh: "付款或签字前读清约定。" }, { en: "Keep a record of communications.", zh: "保留沟通记录。" }],
    source: "https://settlement.org/ontario/housing/rent-a-home/tenant-rights-and-responsibilities/how-often-can-a-landlord-increase-the-rent/", scope: { en: "Ontario rental information", zh: "安省租房资源" },
  },
  {
    slug: "school-registration", topic: "family",
    title: { en: "Getting ready for your child's first school", zh: "为孩子的第一所学校做准备" },
    summary: { en: "Contact the local school board and ask what to prepare for registration and assessment.", zh: "先联系当地教育局，问清注册和入学评估需要准备什么。" },
    sections: [{ title: { en: "Start the conversation early", zh: "早点和学校聊一聊" }, body: { en: "Ask about proof of age, address, immunization records and any previous school reports you have. Let the school know what language support your child may need. Settlement workers can help families navigate the process.", zh: "可以询问年龄和住址证明、疫苗记录，以及已有的成绩单。也把孩子需要的语言支持告诉学校。安置服务人员能协助家庭了解流程。" } }],
    steps: [{ en: "Find the board serving your address.", zh: "找到负责你家地址的教育局。" }, { en: "Ask about interpretation and newcomer support.", zh: "询问翻译和新生支持。" }, { en: "Keep copies of the documents you submit.", zh: "保留所交资料的副本。" }],
    source: "https://settlement.org/ontario/education/elementary-and-secondary-school/enrol-your-child-in-school/how-do-i-enrol-my-child-in-school/", scope: { en: "Ontario schools", zh: "安省学校" },
  },
  {
    slug: "language-in-everyday-life", topic: "language",
    title: { en: "Find a place to practise the language", zh: "找一个能经常开口的地方" },
    summary: { en: "Classes and everyday conversations can work together. Find a format that fits your week.", zh: "课程和生活里的交流可以一起进行，选一个能坚持的方式。" },
    sections: [{ title: { en: "Choose a useful starting point", zh: "选一个适合自己的起点" }, body: { en: "Ask a local provider about ESL classes, assessment and eligibility for funded programmes. Libraries and community groups can be useful places to ask about conversation practice. Explain what you need the language for: work, school or daily life.", zh: "向当地机构了解 ESL、语言评估和资助课程的参加条件。也可以到图书馆和社区机构问问口语练习机会。告诉他们你最需要的是工作、学习还是日常交流。" } }],
    steps: [{ en: "Ask about class times and attendance expectations.", zh: "问清上课时间和出勤安排。" }, { en: "Pick one regular practice opportunity.", zh: "选一个固定的练习机会。" }, { en: "Try a community event with a friend.", zh: "和朋友一起参加一次社区活动。" }],
    source: "https://settlement.org/ontario/education/english-as-a-second-language-esl/esl-for-adults/what-different-kinds-of-esl-programs-are-available/", scope: { en: "Ontario language resources", zh: "安省语言资源" },
  },
  {
    slug: "finding-a-family-doctor", topic: "health",
    title: { en: "Starting your search for a family doctor", zh: "开始寻找家庭医生" },
    summary: { en: "Find the local search route and keep your contact and health-coverage details ready.", zh: "先了解当地的寻找渠道，再准备好联系方式和医保资料。" },
    sections: [{ title: { en: "Use the service for your province", zh: "查看所在省的服务" }, body: { en: "In Ontario, Settlement.Org explains physician search options and links to provincial services. Ask clinics directly whether they accept new patients and what you need to register. Outside Ontario, start with your provincial health service.", zh: "Settlement.Org 整理了安省寻找医生的渠道，并链接省级服务。联系诊所时，可以询问是否接收新病人和登记所需资料。其他省份请从当地卫生服务网站开始。" } }],
    steps: [{ en: "Keep a list of clinics you have contacted.", zh: "记录已经联系过的诊所。" }, { en: "Confirm that your contact details are current.", zh: "确保留下的联系方式有效。" }, { en: "Read the original service information before registering.", zh: "登记前查看服务的原始说明。" }],
    source: "https://settlement.org/ontario/health/find-a-doctor-or-medical-professional/find-a-doctor/how-can-i-find-a-family-doctor/", scope: { en: "Ontario; provincial services differ", zh: "安省；各省服务不同" },
  },
];

export const getGuide = (slug: string) => GUIDES.find((guide) => guide.slug === slug);
export const RESOURCE_REVIEWED_AT = "2026-11-10";

export const JOB_SOURCES = [
  { name: "Job Bank", url: "https://www.jobbank.gc.ca/findajob", scope: { en: "Canada · Government job board", zh: "全国 · 加拿大政府招聘平台" }, body: { en: "Search openings by occupation and location, and explore labour-market information.", zh: "按职业和地区查找招聘信息，也能查看劳动力市场资料。" } },
  { name: "Eluta", url: "https://www.eluta.ca/", scope: { en: "Canada · Employer listings", zh: "全国 · 雇主招聘信息" }, body: { en: "Look for opportunities published on employers' own careers pages.", zh: "寻找由雇主官网发布的招聘机会。" } },
  { name: "CharityVillage", url: "https://charityvillage.com/", scope: { en: "Canada · Community and non-profit work", zh: "全国 · 社区与非营利行业" }, body: { en: "Explore work and volunteer opportunities in the non-profit sector.", zh: "了解非营利行业的工作和志愿机会。" } },
];
