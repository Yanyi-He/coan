/**
 * Privacy policy, terms of use and accessibility statement (/privacy, /terms, /accessibility).
 *
 * Every statement here is checked against the code it describes; when the code changes, change this
 * file in the same commit. Facts about the organisation that only the owner can supply (registered
 * address, privacy contact) come from environment variables and are left out when unset. Service
 * providers are named by category only, and processing locations are not listed (owner, 2026-12-08).
 *
 * `{contact}` in a string is replaced with the privacy contact: the CONTACT_EMAIL address when set,
 * otherwise the Contact us page.
 */

export type Text = { en: string; zh: string };
export type Block = { p: Text } | { list: Text[] };
export type Section = { id: string; title: Text; blocks: Block[] };
export type LegalDoc = { title: Text; effective: string; reviewed: string; sections: Section[] };

const p = (en: string, zh: string): Block => ({ p: { en, zh } });
const list = (...items: [string, string][]): Block => ({ list: items.map(([en, zh]) => ({ en, zh })) });

export const PRIVACY: LegalDoc = {
  title: { en: "Privacy policy", zh: "隐私政策" },
  effective: "2026-12-20",
  reviewed: "2026-12-26",
  sections: [
    {
      id: "accountability",
      title: { en: "Who is responsible", zh: "谁对你的信息负责" },
      blocks: [
        p(
          "The Canadian Observers and Activists Network (COAN), a volunteer-run non-profit, is responsible for the personal information it holds about you. This policy follows the ten fair information principles of Canada's Personal Information Protection and Electronic Documents Act (PIPEDA).",
          "加拿大观察者与行动者网络（COAN）是一个由志愿者运营的非营利组织，对它保存的你的个人信息负责。本政策按加拿大《个人信息保护与电子文件法》（PIPEDA）的十项公平信息原则编写。",
        ),
        p(
          "Questions about privacy, requests and complaints: {contact}. Only volunteers whose role needs it can see members' information, through staff accounts on a separate address that the public cannot reach.",
          "隐私问题、查询请求和投诉请联系：{contact}。只有因职责需要的志愿者才能查看会员信息，而且只能通过单独的管理地址和工作人员账号访问，公众无法进入这个地址。",
        ),
      ],
    },
    {
      id: "collect",
      title: { en: "What we collect and why", zh: "我们收集什么、为什么收集" },
      blocks: [
        p("We collect only what each feature needs. Fields marked optional can be left empty.", "每项功能只收集它需要的信息。标为「选填」的内容可以不填。"),
        list(
          [
            "Your account: email, username, password (stored only as a one-way hash), nickname and its Latin spelling, and, if you add them, a photo, a short bio, city, province, the year you arrived and your newsletter choice. We use these to run your account, show your public profile and send account emails.",
            "账号：邮箱、用户名、密码（只保存单向哈希值）、昵称及其拼音写法；以及你自愿填写的头像、简介、城市、省份、来加拿大的年份和是否订阅通讯。用于运行你的账号、显示公开资料和发送账号相关邮件。",
          ],
          [
            "What you post: forum posts, comments and votes, saved posts, event proposals and items you offer as donations, including their photos and a general pickup area. Posts and comments are public.",
            "你发布的内容：论坛帖子、评论和投票、收藏，你发起的活动，以及你捐赠的物品（含照片和大致的取货区域）。帖子和评论是公开的。",
          ],
          [
            "Private messages between members, to deliver them.",
            "会员之间的私信，用于送达。",
          ],
          [
            "Mentorship: the profile you write, including optional details such as immigration status, gender and age range, and your contact details. Contact details are encrypted and shown only to the person you are matched with. Listing in the public directory needs your separate consent.",
            "结伴计划：你填写的档案，包括移民身份、性别、年龄段等选填信息，以及联系方式。联系方式加密保存，只对与你匹配成功的人可见。出现在公开名录里需要你单独同意。",
          ],
          [
            "Events: your registrations, waitlist position and check-in, to manage seats and send reminders.",
            "活动：你的报名、候补位置和签到记录，用于管理名额和发送提醒。",
          ],
          [
            "Points: the points ledger, your redemptions and donations, to run the points shop.",
            "积分：积分流水、兑换和捐赠记录，用于运行积分商城。",
          ],
          [
            "The settlement advisor: your questions, with email addresses, phone numbers and similar identifiers removed before they are stored or sent anywhere, the answers and your ratings. Your province, city and arrival year, if you gave them, tailor the answers. Ratings help the advisor choose better ways to answer.",
            "落地顾问：你的提问（在保存或发送之前会去掉邮箱、电话等身份信息）、回答和你的评价。如果你填写了省份、城市和来加拿大的年份，会用来让回答更贴合你的情况。评价用来帮助顾问选择更好的回答方式。",
          ],
          [
            "Chat now: the question you type is sent to an AI service with email addresses, phone numbers and similar identifiers removed, to suggest the right page. We do not save the conversation; it stays in your browser tab.",
            "在线咨询：你输入的问题会在去掉邮箱、电话等身份信息后发送给 AI 服务，用来推荐合适的页面。我们不保存对话内容，它只留在你的浏览器标签页里。",
          ],
          [
            "Speaking coach. If you use the microphone, speech recognition runs on your device. We send the text you choose to submit and earlier turns in that exercise to an AI service for feedback. COAN saves the dialogue and feedback so you can resume or review it. Use fictional details.",
            "口语教练使用设备本地语音识别。你确认发送的文字和本次练习的前几轮对话会交给 AI 服务生成反馈。COAN 保存对话与反馈，供你继续练习和回顾。请使用虚构信息。",
          ],
          [
            "Vocabulary practice. This browser stores the terms you review, the time, practice mode and rating. Opening the exercise while signed in merges guest reviews into that account and syncs them between devices. Clear site data to remove local copies on a shared device.",
            "背单词时，浏览器保存复习的词条、时间、练习方式和评分。登录后打开练习，访客记录会并入该账号并在设备间同步。在共用设备上，可以清除网站数据以移除本地副本。",
          ],
          [
            "Résumé reviews: the file you upload is deleted as soon as it has been read. We keep the extracted text with your name and contact details replaced by placeholders, the job posting, the report and the rewritten version, for 30 days. Your name and contact details are kept encrypted beside them for the same time, only so that the résumé you download can include them.",
            "简历评审：你上传的文件读取后立即删除。我们保存提取出的文字（姓名和联系方式已替换为占位符）、岗位描述、评审报告和改写后的版本，保存 30 天。姓名和联系方式在同一期限内另外加密保存，只用来填回你下载的简历。",
          ],
          [
            "Career answers: when you tell the career advisor about a skill or a number, we keep your answer so that you are not asked again. You can see and delete these answers on the career advisor page.",
            "求职问答：你告诉求职顾问的技能和数字会保存下来，下次不再重复提问。你可以在求职顾问页查看和删除。",
          ],
          [
            "If you tick the box that lets us improve the advisor: the scores, counts and rating of that review, without any text, your name or your account.",
            "如果你勾选「用来改进求职顾问」：保存那次评审的分数、次数和你的评分，不含任何文字，也不含你的姓名和账号。",
          ],
          [
            "Forms you send us (volunteer applications, the contact form, speaking-practice requests): the details you enter, including a résumé if you attach one, to reply and follow up.",
            "你提交的表单（志愿者申请、联系表单、口语练习预约）：你填写的内容，包括你附上的简历，用于回复和跟进。",
          ],
          [
            "The newsletter: your email, language and a record of when and where you agreed. You confirm by email before anything is sent, and every issue has an unsubscribe link.",
            "通讯：你的邮箱、语言，以及你在何时何处同意订阅的记录。订阅需要先通过邮件确认，每一期都附有退订链接。",
          ],
          [
            "Technical information: a session cookie (coan_sid, 14 days) that keeps you signed in, a language cookie (coan_locale, one year) set only when you choose a language, and small settings kept in your browser tab. Server logs record the address requested, the result, the time taken and, when you are signed in, your account number; they are overwritten as they rotate. Your IP address is not written to these logs; it is used to limit repeated requests and failed sign-ins, in counters that expire within an hour, and is passed to the automatic security check that some forms run against bots.",
            "技术信息：保持登录状态的会话 cookie（coan_sid，14 天）；只在你选择语言时设置的语言 cookie（coan_locale，一年）；以及保存在浏览器标签页里的少量设置。服务器日志记录请求的地址、结果、耗时，以及登录时你的账号编号，日志会循环覆盖。你的 IP 地址不写入这些日志，只用于限制过于频繁的请求和登录失败（计数在一小时内过期），并提供给部分表单使用的自动防机器人安全验证。",
          ],
        ),
        p("We do not use advertising cookies, and we do not sell personal information.", "我们不使用广告 cookie，也不出售个人信息。"),
      ],
    },
    {
      id: "consent",
      title: { en: "Consent", zh: "同意" },
      blocks: [
        p(
          "By creating an account and using a feature, you agree to the uses described for it here. Some uses ask for separate consent: the public mentorship directory, the newsletter and résumé reviews. You can withdraw consent at any time: change your settings, unsubscribe, remove a profile, or close your account.",
          "创建账号并使用某项功能，即表示你同意本政策为该功能说明的用途。有些用途需要单独同意：结伴公开名录、通讯和简历评审。你可以随时撤回同意：修改设置、退订、删除档案或注销账号。",
        ),
      ],
    },
    {
      id: "providers",
      title: { en: "Service providers and disclosure", zh: "服务商与信息披露" },
      blocks: [
        p("We use a small number of service providers, who process information on our behalf to provide their service:", "我们使用少数几类服务商，它们代表我们处理信息，以提供各自的服务："),
        list(
          ["Hosting: the servers that run the site and its database.", "主机托管：运行网站和数据库的服务器。"],
          [
            "Content delivery and security: serves pages, protects the site from attacks and runs the security check on forms.",
            "内容分发与安全：提供页面、保护网站免受攻击，并运行表单上的安全验证。",
          ],
          ["Email delivery: sends account emails, event reminders and the newsletter.", "邮件发送：发送账号邮件、活动提醒和通讯。"],
          [
            "AI services: answer settlement and Chat now questions, provide speaking practice, review and rewrite résumés, and translate member posts between English and Chinese. They receive only the text needed for the task, with contact details removed or replaced by placeholders.",
            "AI 服务：回答落地问题和在线咨询、提供口语练习反馈、评审和改写简历，并在英文和中文之间翻译会员的帖子。它们只收到完成任务所需的文字，联系方式已去掉或替换为占位符。",
          ],
          [
            "Error monitoring: technical details of errors, never the contents of forms or questions.",
            "错误监控：错误的技术细节，从不包含表单内容或提问内容。",
          ],
        ),
        p(
          "We disclose personal information to anyone else only with your consent or where the law requires it.",
          "除非得到你的同意或法律要求，我们不会向其他任何人披露个人信息。",
        ),
      ],
    },
    {
      id: "retention",
      title: { en: "How long we keep it", zh: "保存多久" },
      blocks: [
        list(
          ["Account, posts, messages, assistant conversations and points: until you close your account.", "账号、帖子、私信、助手对话和积分：直到你注销账号。"],
          ["Résumé reviews, with the encrypted contact details: 30 days, then deleted automatically. You can delete one sooner.", "简历评审和其中加密的联系方式：30 天，之后自动删除；你也可以提前删除。"],
          ["Speaking exercises are available for 30 days from creation. You can delete them earlier. An hourly job removes expired sessions.", "口语练习从创建起可回顾 30 天，支持提前删除。系统每小时清理过期会话。"],
          ["Synced vocabulary progress stays until you close your account. Browser copies stay until you clear site data.", "同步的词库进度保存至账号注销。本地副本保留至清除网站数据。"],
          ["Career answers: until you delete them or close your account.", "求职问答：保存到你删除或注销账号为止。"],
          ["Scores kept to improve the career advisor: they carry no text and no link to you, so they stay.", "用来改进求职顾问的分数：不含文字，也无法对应到你，所以会保留。"],
          ["Forms you send us: until you ask us to delete them or close your account.", "你提交的表单：直到你要求删除或注销账号。"],
          ["Server logs: overwritten as they rotate.", "服务器日志：循环覆盖。"],
        ),
        p(
          "When you close your account, your profile and photo, mentorship contact details, assistant conversations, speaking exercises, synced vocabulary progress, résumé reviews and career answers, the private messages you sent, notifications and the forms you sent us are deleted at once. Your posts and comments are emptied and marked deleted. The points ledger and past orders and donations stay without your name, because our records depend on them.",
          "注销账号时，你的个人资料和头像、结伴联系方式、助手对话、口语练习、同步的词库进度、简历评审和求职问答、你发出的私信、通知和你提交的表单会立即删除。你的帖子和评论会被清空并标为已删除。积分流水和过去的兑换、捐赠记录会去掉你的姓名后保留，因为我们的账目依赖这些记录。",
        ),
      ],
    },
    {
      id: "accuracy",
      title: { en: "Keeping it accurate", zh: "信息的准确性" },
      blocks: [p("You can correct your profile at any time in Settings.", "你可以随时在「设置」里更正你的资料。")],
    },
    {
      id: "safeguards",
      title: { en: "Safeguards", zh: "安全措施" },
      blocks: [
        list(
          ["Every connection uses HTTPS.", "所有连接都使用 HTTPS。"],
          ["Passwords are stored only as one-way hashes.", "密码只保存单向哈希值。"],
          ["Mentorship contact details are encrypted in the database.", "结伴联系方式在数据库中加密保存。"],
          [
            "Your browser holds only a random session number; sign-in tokens stay on our server.",
            "你的浏览器只保存一个随机的会话编号，登录令牌留在我们的服务器上。",
          ],
          [
            "Uploaded photos are re-encoded, which removes location and camera data.",
            "上传的照片会重新编码，其中的位置和相机信息会被去掉。",
          ],
          ["Staff tools are on a separate address that only approved staff can reach.", "管理工具在单独的地址上，只有获批的工作人员才能访问。"],
        ),
      ],
    },
    {
      id: "access",
      title: { en: "Seeing, downloading and deleting your information", zh: "查看、下载和删除你的信息" },
      blocks: [
        p(
          "In Settings you can download a copy of everything stored about your account and close your account. For anything else, such as information from a form you sent while signed out, write to {contact}.",
          "在「设置」里，你可以下载账号相关的全部数据，也可以注销账号。其他请求，例如你在未登录时提交的表单信息，请联系 {contact}。",
        ),
      ],
    },
    {
      id: "changes",
      title: { en: "Changes and complaints", zh: "政策变更与投诉" },
      blocks: [
        p(
          "We post any change to this policy on this page with a new effective date. If you are not satisfied with how we handle a concern, you can contact the Office of the Privacy Commissioner of Canada at priv.gc.ca.",
          "本政策如有变更，会在本页公布并更新生效日期。如果你对我们处理问题的方式不满意，可以联系加拿大隐私专员办公室（priv.gc.ca）。",
        ),
      ],
    },
  ],
};

export const TERMS: LegalDoc = {
  title: { en: "Terms of use", zh: "使用条款" },
  effective: "2026-12-20",
  reviewed: "2026-12-13",
  sections: [
    {
      id: "about",
      title: { en: "About these terms", zh: "关于本条款" },
      blocks: [
        p(
          "These terms apply when you use the COAN website. COAN is a volunteer-run non-profit community for people new to Canada. By using the site or creating an account, you agree to them.",
          "使用 COAN 网站时适用本条款。COAN 是一个面向加拿大新移民、由志愿者运营的非营利社区。使用本网站或创建账号，即表示你同意本条款。",
        ),
      ],
    },
    {
      id: "accounts",
      title: { en: "Your account", zh: "你的账号" },
      blocks: [
        list(
          ["One account per person, with an email address you can receive mail at.", "每人一个账号，并使用你能收到邮件的邮箱。"],
          [
            "Verify your email before posting, messaging, registering for events, redeeming points or using the assistants.",
            "在发帖、发私信、报名活动、兑换积分或使用 AI 助手之前，请先验证邮箱。",
          ],
          ["Keep your password private. You are responsible for what happens under your account.", "请妥善保管密码。你需要对你账号下发生的行为负责。"],
        ),
      ],
    },
    {
      id: "guidelines",
      title: { en: "Community guidelines", zh: "社区规范" },
      blocks: [
        list(
          ["Be respectful. No harassment, hate or discrimination of any kind.", "尊重他人。禁止任何形式的骚扰、仇恨和歧视。"],
          ["No spam, advertising, scams or recruiting for paid schemes.", "禁止垃圾信息、广告、诈骗，以及为付费项目拉人。"],
          ["Don't share anyone's personal information without their permission.", "未经同意，不要公开他人的个人信息。"],
          ["Nothing illegal, and nothing that infringes someone else's rights.", "不得发布违法内容或侵犯他人权利的内容。"],
          [
            "Give honest information. If you are not sure, say so, and point to an official source.",
            "提供真实的信息。不确定时请说明，并给出官方来源。",
          ],
        ),
        p(
          "Use the report button on posts and comments. Moderators may remove content that breaks these guidelines and may suspend accounts that keep doing so.",
          "看到违规内容请使用帖子和评论上的举报按钮。版主可以删除违反规范的内容，并暂停屡次违规的账号。",
        ),
      ],
    },
    {
      id: "content",
      title: { en: "Your content", zh: "你发布的内容" },
      blocks: [
        p(
          "You keep ownership of what you post. You allow COAN to store, display and format it on the site, and to translate it between English and Chinese, including by machine translation, so members using either language can read it. When you delete a post or close your account, we stop showing your words.",
          "你发布的内容归你所有。你允许 COAN 在网站上保存、展示和排版这些内容，并在英文和中文之间翻译（包括机器翻译），让使用两种语言的会员都能阅读。你删除帖子或注销账号后，我们不再展示你的内容。",
        ),
      ],
    },
    {
      id: "advice",
      title: { en: "Information, not advice", zh: "信息不构成专业建议" },
      blocks: [
        p(
          "Information on COAN, including answers from the settlement advisor and résumé reviews, is general information. It is not legal, immigration, tax, financial or medical advice. Automated answers can be wrong: check official government sources before you act, and speak to a licensed professional for your situation.",
          "COAN 上的信息，包括落地顾问的回答和简历评审，都是一般性信息，不构成法律、移民、税务、财务或医疗建议。自动生成的回答可能有误：行动之前请核对政府官方信息，并针对你的情况咨询持证专业人士。",
        ),
      ],
    },
    {
      id: "points",
      title: { en: "Points and the points shop", zh: "积分与积分商城" },
      blocks: [
        list(
          [
            "Points recognise taking part. They have no cash value and cannot be sold, transferred or exchanged for money.",
            "积分用来鼓励参与，没有现金价值，不能出售、转让或兑换成钱。",
          ],
          [
            "Shop services are given by volunteers and depend on their availability. A cancelled order returns its points.",
            "商城里的服务由志愿者提供，取决于他们的时间安排。取消的兑换会退回积分。",
          ],
          ["We may change how points are earned and what they can be used for.", "我们可能调整积分的获得方式和用途。"],
          ["Points end when an account is closed.", "账号注销后，积分随之失效。"],
        ),
      ],
    },
    {
      id: "meeting",
      title: { en: "Events, mentorship and meeting in person", zh: "活动、结伴与线下见面" },
      blocks: [
        p(
          "Mentors and event hosts are volunteers, not professional advisers. Arrangements between members are between those members. Meet in public places, and tell us about anything that makes you feel unsafe.",
          "导师和活动组织者都是志愿者，不是专业顾问。会员之间的约定由会员自行负责。线下见面请选择公共场所，遇到让你感到不安全的情况请告诉我们。",
        ),
      ],
    },
    {
      id: "availability",
      title: { en: "Availability and liability", zh: "服务可用性与责任" },
      blocks: [
        p(
          "We run the site with care, but it is offered as is: features may change, pause or stop. To the extent the law allows, COAN is not liable for indirect losses arising from using the site or relying on its content.",
          "我们会认真运营网站，但网站按现状提供：功能可能调整、暂停或停止。在法律允许的范围内，COAN 不对因使用本网站或依赖其内容而产生的间接损失负责。",
        ),
      ],
    },
    {
      id: "ending",
      title: { en: "Closing your account", zh: "注销账号" },
      blocks: [
        p(
          "You can close your account at any time in Settings; the privacy policy explains what is deleted and what is kept. We may suspend an account that seriously or repeatedly breaks these terms.",
          "你可以随时在「设置」里注销账号，隐私政策说明了哪些信息会被删除、哪些会保留。对于严重或屡次违反本条款的账号，我们可能暂停其使用。",
        ),
      ],
    },
    {
      id: "changes",
      title: { en: "Changes and contact", zh: "条款变更与联系方式" },
      blocks: [
        p(
          "We post changes on this page with a new effective date. Questions about these terms: {contact}.",
          "条款如有变更，会在本页公布并更新生效日期。关于本条款的问题，请联系 {contact}。",
        ),
      ],
    },
  ],
};

export const ACCESSIBILITY: LegalDoc = {
  title: { en: "Accessibility statement", zh: "无障碍声明" },
  effective: "2026-12-20",
  reviewed: "2026-12-13",
  sections: [
    {
      id: "goal",
      title: { en: "Our goal", zh: "我们的目标" },
      blocks: [
        p(
          "We want everyone to be able to use COAN, whatever device, language or assistive technology they use. We aim to meet the Web Content Accessibility Guidelines (WCAG) 2.1 at level AA.",
          "我们希望每个人都能使用 COAN，无论使用什么设备、语言或辅助技术。我们的目标是达到《网页内容无障碍指南》（WCAG）2.1 的 AA 级。",
        ),
      ],
    },
    {
      id: "done",
      title: { en: "What we do", zh: "我们做了什么" },
      blocks: [
        list(
          ["Every page works with a keyboard, with a visible focus outline and a link to skip to the content.", "每个页面都可以用键盘操作，有清晰的焦点框和「跳到正文」链接。"],
          ["Each page declares its language. Language exercises also include examples and translations.", "每个页面都声明了语言，语言练习还会显示例句和译文。"],
          ["Images that carry meaning have text alternatives; decorative images are hidden from screen readers.", "有意义的图片都有替代文字，装饰性图片对读屏软件隐藏。"],
          ["Forms have labels and explain errors in words, not only with colour.", "表单都有标签，错误会用文字说明，不只靠颜色提示。"],
          [
            "Moving content can be paused, and animation is turned off when your device asks for reduced motion.",
            "动态内容可以暂停；当你的设备设置为减少动态效果时，动画会关闭。",
          ],
          [
            "We run automated checks for overlapping content, covered controls and targets smaller than 24 pixels, in both languages and at five screen widths.",
            "我们用自动检查在两种语言、五种屏幕宽度下查找内容重叠、被遮挡的控件和小于 24 像素的点击目标。",
          ],
        ),
      ],
    },
    {
      id: "known",
      title: { en: "Known issues", zh: "已知问题" },
      blocks: [
        list(
          ["Photos that members upload, such as donated items, have no text descriptions yet.", "会员上传的照片（例如捐赠物品）目前还没有文字描述。"],
          [
            "Posts translated by machine can read awkwardly. Each one is labelled, and the original is available in the other language.",
            "机器翻译的帖子读起来可能不够通顺。每条译文都有标注，原文可以在另一种语言下查看。",
          ],
          [
            "The security check on some forms is run by a third party. If it stops you, contact us and we will help another way.",
            "部分表单上的安全验证由第三方提供。如果它让你无法继续，请联系我们，我们会用其他方式帮你。",
          ],
          ["Documents and sites we link to are run by others and may not be accessible.", "我们链接到的文件和网站由他人运营，不一定符合无障碍要求。"],
        ),
      ],
    },
    {
      id: "feedback",
      title: { en: "Tell us about a barrier", zh: "告诉我们遇到的障碍" },
      blocks: [
        p(
          "If something on COAN is hard to use, tell us what you were trying to do and what happened: {contact}. We will reply and, where we can, offer the information in another format.",
          "如果 COAN 上的某些内容难以使用，请告诉我们你想做什么、遇到了什么情况：{contact}。我们会回复你，并尽可能用其他方式提供相关信息。",
        ),
      ],
    },
  ],
};
