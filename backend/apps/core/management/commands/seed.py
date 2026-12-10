"""Populate a fresh database with realistic demo content (idempotent).

python manage.py seed            # everything
python manage.py seed --only kb  # just the knowledge base
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.core.fields import i18n
from apps.core.translation import detect_source_language, set_human_translation

User = get_user_model()

COMMUNITIES = [
    (
        "newcomers",
        "Newcomers",
        "新移民报到",
        "Introduce yourself and ask anything about your first months.",
        "刚落地？来打个招呼，问问前几个月的大小事。",
        "#1C4155",
    ),
    (
        "housing",
        "Housing",
        "租房买房",
        "Renting, leases, roommates and buying a first home.",
        "租房、合同、合租与首次买房。",
        "#2E6150",
    ),
    (
        "careers",
        "Careers",
        "求职职场",
        "Résumés, interviews, licensing and workplace culture.",
        "简历、面试、职业认证与职场文化。",
        "#7A4B1E",
    ),
    (
        "immigration",
        "Immigration",
        "身份移民",
        "PR, permits and citizenship — share experience, not legal advice.",
        "枫叶卡、工签学签与入籍——分享经验，不构成法律意见。",
        "#4B3A78",
    ),
    ("money", "Money & tax", "理财报税", "Banking, credit, taxes and benefits.", "银行、信用、报税与福利。", "#185A6B"),
    (
        "family",
        "Family & school",
        "教育育儿",
        "Schools, daycare and raising kids in Canada.",
        "择校、托儿与在加拿大养育孩子。",
        "#8A2F3A",
    ),
    (
        "life",
        "Everyday life",
        "生活日常",
        "Transit, winter, food, health and everything else.",
        "交通、过冬、美食、健康和生活点滴。",
        "#3D5A40",
    ),
]

# username, nickname, city, province, year landed, bio, the bio in the other language
MEMBERS = [
    (
        "lin_wei",
        "Lin Wei",
        "Toronto",
        "ON",
        2023,
        "Software engineer. Landed in 2023, happy to help with tech job hunting.",
        "软件工程师，2023 年落地，乐意帮大家找科技行业的工作。",
    ),
    (
        "chen_yu",
        "陈雨",
        "Markham",
        "ON",
        2024,
        "两个孩子的妈妈，正在研究学区和托儿。",
        "Mother of two, looking into school zones and child care.",
    ),
    ("zhang_hao", "张浩", "Vancouver", "BC", 2022, "Accountant, CPA candidate.", "会计，正在考 CPA。"),
    (
        "li_na",
        "李娜",
        "Toronto",
        "ON",
        2025,
        "刚落地多伦多，什么都想问。",
        "Just landed in Toronto, with questions about everything.",
    ),
    (
        "wang_jie",
        "Wang Jie",
        "Mississauga",
        "ON",
        2019,
        "Nurse, went through the NNAS process. Ask me anything.",
        "护士，走过 NNAS 认证流程，欢迎提问。",
    ),
]

# community, author, kind, title, body, (title, body) in the other language
POSTS = [
    (
        "newcomers",
        "li_na",
        "question",
        "落地第一周应该先办哪些事？",
        "刚到多伦多三天，手机卡已经办好了。SIN、银行卡、OHIP 应该按什么顺序办？有没有需要预约的？",
        (
            "What should I sort out in my first week?",
            "I arrived in Toronto three days ago and already have a phone plan. In what order should I get my SIN, "
            "a bank account and OHIP? Do any of them need an appointment?",
        ),
    ),
    (
        "housing",
        "chen_yu",
        "question",
        "房东要求一次付 6 个月房租，合法吗？",
        "看了 North York 一个两室公寓，房东说因为我们没有加拿大信用记录，要先付半年房租。这在安省合法吗？有没有其他办法？",
        (
            "My landlord wants six months' rent up front. Is that legal?",
            "We viewed a two-bedroom apartment in North York. The landlord says that because we have no Canadian "
            "credit history, we have to pay half a year's rent first. Is that legal in Ontario? Are there other options?",
        ),
    ),
    (
        "careers",
        "lin_wei",
        "text",
        "From 0 interviews to 3 offers: what changed in my job search",
        "When I arrived I sent 200 applications and heard nothing. Three things changed my results:\n\n"
        "1. I rewrote my résumé around outcomes, not responsibilities.\n2. I went to two meetups a week and asked for "
        "referrals instead of jobs.\n3. I practised behavioural interviews with a mentor from COAN.\n\nHappy to answer questions.",
        (
            "从零面试到三份录用：我的求职改变了什么",
            "刚来的时候我投了 200 份简历，没有任何回音。后来三件事改变了结果：\n\n"
            "1. 围绕成果而不是职责重写简历。\n2. 每周参加两次行业聚会，请人内推，而不是直接要工作。\n"
            "3. 和 COAN 的一位导师练习行为面试。\n\n有问题欢迎提问。",
        ),
    ),
    (
        "money",
        "zhang_hao",
        "text",
        "新移民第一年报税的 5 个常见错误",
        "做了几年报税志愿者，总结几个新移民最常见的问题：\n\n1. 没有申报入境日期\n2. 以为没收入就不用报税\n"
        "3. 漏报海外资产（T1135）\n4. 不知道可以申请 GST/HST 抵免和牛奶金\n5. 找了收费很高但不专业的代理",
        (
            "5 common tax mistakes in a newcomer's first year",
            "After a few years as a volunteer tax preparer, these are the problems I see most often:\n\n"
            "1. Not reporting your date of entry\n2. Assuming you don't need to file if you had no income\n"
            "3. Leaving out foreign assets (T1135)\n4. Not knowing about the GST/HST credit and the Canada Child Benefit\n"
            "5. Paying a lot for an agent who doesn't know the rules",
        ),
    ),
    (
        "immigration",
        "wang_jie",
        "question",
        "PR card renewal — how early should I apply?",
        "My PR card expires next spring and I travel for work. How long is processing right now, and is it safe "
        "to travel while the renewal is in progress?",
        (
            "枫叶卡续签要提前多久申请？",
            "我的枫叶卡明年春天到期，工作上经常出差。现在审理要多久？续签期间出境安全吗？",
        ),
    ),
    (
        "life",
        "li_na",
        "text",
        "第一次在多伦多过冬，求装备清单",
        "从广州来的，完全没有过冬经验。羽绒服、雪地靴、手套要买什么级别的？在哪里买性价比高？",
        (
            "My first Toronto winter: what gear do I need?",
            "I'm from Guangzhou and have never lived through a real winter. What kind of down jacket, snow boots and "
            "gloves should I buy, and where can I find good value?",
        ),
    ),
    (
        "family",
        "chen_yu",
        "question",
        "Kindergarten registration: public or Catholic board?",
        "We're in Markham with a 4-year-old. What's the practical difference between the public and Catholic boards?",
        (
            "幼儿园报名：选公立还是天主教教育局？",
            "我们住在万锦，孩子 4 岁。公立和天主教教育局在实际上有什么区别？",
        ),
    ),
]

EVENTS = [
    (
        "official",
        "info_session",
        6,
        18,
        2,
        "Your first 90 days in Canada",
        "落地 90 天生存指南",
        "SIN, health cards, banking and housing — a practical walkthrough with Q&A.",
        "SIN、医保卡、银行和租房，一次讲清楚，现场答疑。",
        "COAN Community Room",
        "Toronto",
        False,
        60,
        0,
    ),
    (
        "official",
        "career",
        11,
        18,
        3,
        "Tech résumé clinic and mock interviews",
        "科技行业简历修改与模拟面试",
        "One-on-one résumé reviews with hiring managers, then mock behavioural interviews.",
        "招聘经理一对一改简历，并进行行为面试模拟。",
        "Toronto Reference Library",
        "Toronto",
        False,
        30,
        0,
    ),
    (
        "official",
        "workshop",
        17,
        19,
        2,
        "Understanding credit scores (online)",
        "读懂加拿大信用分（线上）",
        "How credit is calculated, how to build it from zero, and the mistakes to avoid.",
        "信用分怎么算、如何从零建立、哪些坑要避开。",
        "",
        "",
        True,
        200,
        0,
    ),
    (
        "official",
        "family",
        24,
        10,
        3,
        "Winter gear swap for newcomer families",
        "新移民家庭冬衣交换日",
        "Bring outgrown winter clothes, take what you need. Free hot drinks.",
        "带来孩子穿不下的冬衣，带走你需要的。提供免费热饮。",
        "Markham Civic Centre",
        "Markham",
        False,
        80,
        0,
    ),
    (
        "community",
        "social",
        9,
        14,
        3,
        "Saturday hike at Rouge National Urban Park",
        "周六胭脂国家城市公园徒步",
        "Easy 8 km loop. Carpool from Finch station. All levels welcome.",
        "轻松 8 公里环线，Finch 站拼车出发，欢迎所有人。",
        "Rouge Park Visitor Centre",
        "Toronto",
        False,
        20,
        0,
    ),
    (
        "community",
        "networking",
        14,
        19,
        2,
        "Accounting professionals coffee chat",
        "会计行业咖啡交流",
        "CPA candidates and practising accountants share pathways and job leads.",
        "CPA 在读和执业会计师分享入行路径与工作机会。",
        "Union Station",
        "Toronto",
        False,
        12,
        1500,
    ),
]

# Only services our volunteers give, redeemed with points. Nothing here costs COAN money to supply
# (no gift cards, transit cards, passes or merchandise).
PRODUCTS = [
    (
        "resume-review",
        "Résumé review with a volunteer recruiter",
        "志愿招聘官简历精修",
        "service",
        "booking",
        300,
        50,
        1,
        "",
        "45-minute video session plus written feedback.",
        "45 分钟视频会面并提供书面反馈。",
        "",
    ),
    (
        "interview-practice",
        "Mock interview with a volunteer",
        "志愿者模拟面试",
        "service",
        "booking",
        400,
        30,
        1,
        "",
        "45-minute mock interview by video, with written notes afterwards.",
        "45 分钟视频模拟面试，结束后提供书面反馈。",
        "new",
    ),
    (
        "language-partner",
        "Four weeks with an English conversation partner",
        "四周英语口语伙伴",
        "service",
        "booking",
        500,
        30,
        1,
        "",
        "Weekly 1-hour conversation with a trained volunteer.",
        "每周 1 小时，与受训志愿者练口语。",
        "",
    ),
    (
        "coding-partner",
        "Four weeks with a coding practice partner",
        "四周刷题伴侣",
        "service",
        "booking",
        500,
        20,
        1,
        "",
        "Weekly 1-hour session working through interview problems with a volunteer engineer.",
        "每周 1 小时，与志愿工程师一起练面试算法题。",
        "new",
    ),
]

# username, headline, education, occupation, industry, offers, languages, city, province, capacity,
# (headline, occupation) in Chinese. The bio is the member's bio.
MENTORS = [
    (
        "lin_wei",
        "Software engineer helping with tech job searches",
        "bachelor",
        "Software engineer",
        "tech",
        ["resume", "interview", "job_search", "networking"],
        ["zh", "en"],
        "Toronto",
        "ON",
        3,
        ("软件工程师，帮你准备科技行业求职", "软件工程师"),
    ),
    (
        "wang_jie",
        "Registered nurse; walked the NNAS and CNO path",
        "bachelor",
        "Registered nurse",
        "healthcare",
        ["credential_recognition", "career_change", "healthcare"],
        ["zh", "en"],
        "Mississauga",
        "ON",
        2,
        ("注册护士，走过 NNAS 和 CNO 认证流程", "注册护士"),
    ),
    (
        "zhang_hao",
        "Accountant — taxes, banking and CPA pathway",
        "master",
        "Senior accountant",
        "finance",
        ["tax", "banking_credit", "career_change"],
        ["zh", "en", "yue"],
        "Vancouver",
        "BC",
        2,
        ("会计师：报税、银行和 CPA 路径", "高级会计师"),
    ),
]


class Command(BaseCommand):
    help = "Seed demo content: knowledge base, CMS pages, forum, events, shop and mentors."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--only", choices=["kb", "cms", "forum", "events", "shop", "mentorship", "jobs", "language"]
        )

    def handle(self, *args: Any, **opts: Any) -> None:
        steps = {
            "kb": self.seed_kb,
            "cms": self.seed_cms,
            "forum": self.seed_forum,
            "events": self.seed_events,
            "shop": self.seed_shop,
            "mentorship": self.seed_mentorship,
            "jobs": self.seed_jobs,
            "language": self.seed_language,
        }
        self.admin = self.seed_users()
        for name, fn in steps.items():
            if opts["only"] in (None, name):
                with transaction.atomic():
                    fn()
                self.stdout.write(self.style.SUCCESS(f"✓ {name}"))

    def seed_language(self) -> None:
        """Daily expressions (sourced) and the feeds the weekly reading is chosen from."""
        from apps.language.seeding import seed_language

        expressions, sources = seed_language()
        self.stdout.write(f"  expressions: {expressions}, reading sources: {sources}")

    def seed_jobs(self) -> None:
        """Job boards to crawl (real employers, checked by hand); postings come from the crawler."""
        from apps.jobs.seeding import seed_sources

        created, updated = seed_sources()
        self.stdout.write(f"  job sources: {created} new, {updated} updated")

    # ------------------------------------------------------------------
    def seed_users(self) -> Any:
        from apps.accounts import signals as account_signals

        admin, created = User.objects.get_or_create(
            username="coan_admin",
            defaults={
                "email": f"admin@{settings.SITE_DOMAIN}",
                "display_name": "COAN Team",
                "is_staff": True,
                "is_superuser": True,
                "role": "staff",
                "email_verified_at": timezone.now(),
            },
        )
        if created:
            password = os.environ.get("SEED_ADMIN_PASSWORD", "change-me-now-please")
            admin.set_password(password)
            admin.save()
            account_signals.user_registered.send(sender=User, user=admin)
            self.stdout.write(f"Admin login: coan_admin / {password}")
        for username, name, city, province, year, bio, bio_other in MEMBERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": f"{username}@example.com",
                    "display_name": name,
                    "city": city,
                    "province": province,
                    "arrived_year": year,
                    "bio": bio,
                    "email_verified_at": timezone.now(),
                    "preferred_language": "zh" if any("一" <= c <= "鿿" for c in name) else "en",
                },
            )
            if created:
                user.set_password("demo-password-123")
                user.bio_language = detect_source_language(bio)
                user.save()
                other = "en" if user.bio_language == "zh" else "zh"
                set_human_translation(user, other, {"bio": bio_other})
                account_signals.user_registered.send(sender=User, user=user)
        return admin

    def seed_kb(self) -> None:
        from apps.agent.knowledge_loader import load_all

        self.stdout.write(f"  {load_all()} knowledge documents")

    def seed_cms(self) -> None:
        from wagtail.models import Locale, Page, Site

        from apps.cms.models import HomePage, StoryIndexPage

        if HomePage.objects.exists():
            return
        en = Locale.objects.get_or_create(language_code="en")[0]
        zh = Locale.objects.get_or_create(language_code="zh-hans")[0]
        root = Page.get_first_root_node()
        # Wagtail's own migrations add a "Welcome" placeholder page with the slug "home" and point
        # the default Site at it. Move it aside now and delete it once our home page has the site.
        placeholder = root.get_children().filter(slug="home").first()
        if placeholder is not None:
            placeholder.slug = "wagtail-welcome"
            placeholder.save()
        ack_en = (
            "COAN is based in Tkaronto (Toronto), on the traditional territory of many nations including "
            "the Mississaugas of the Credit, the Anishnabeg, the Chippewa, the Haudenosaunee and the Wendat peoples."
        )
        ack_zh = (
            "COAN 位于 Tkaronto（多伦多），这里是包括 Mississaugas of the Credit、Anishnabeg、Chippewa、"
            "Haudenosaunee 和 Wendat 在内的众多原住民族的传统领地。"
        )
        home = root.add_child(
            instance=HomePage(
                title="COAN",
                slug="home",
                locale=en,
                hero_title="Together,\nWe Grow",
                hero_subtitle="COAN connects newcomers of every background with practical help and people "
                "who have been there. You do not have to figure it all out alone.",
                mission="<p>A place to ask the small questions, find your next opportunity "
                "and feel a little more at home.</p>",
                impact=[],
                land_acknowledgement=ack_en,
            )
        )
        home_zh = root.add_child(
            instance=HomePage(
                title="COAN",
                slug="home-zh",
                locale=zh,
                translation_key=home.translation_key,
                hero_title="携手同行，\n共同成长",
                hero_subtitle="COAN 把实用信息和愿意帮忙的人连在一起。无论你来自哪里，新生活都可以有人同行。",
                mission="<p>有地方问问小事，有人一起找机会，也慢慢找到家的感觉。</p>",
                impact=[],
                land_acknowledgement=ack_zh,
            )
        )
        site = Site.objects.filter(is_default_site=True).first()
        if site:
            site.root_page = home
            site.save()
        else:
            Site.objects.create(hostname="localhost", port=80, root_page=home, is_default_site=True, site_name="COAN")
        if placeholder is not None:
            placeholder.delete()

        # Stories are published by the Content Production Department in the CMS; nothing is seeded.
        for parent, locale, idx in ((home, en, "en"), (home_zh, zh, "zh")):
            parent.add_child(
                instance=StoryIndexPage(
                    title="Stories" if idx == "en" else "故事",
                    slug="stories",
                    locale=locale,
                    intro="What our community is doing." if idx == "en" else "社区里正在发生的事。",
                )
            )

    def seed_forum(self) -> None:
        from apps.forum import services as forum
        from apps.forum.models import Community, Post

        for i, (slug, en, zh, d_en, d_zh, color) in enumerate(COMMUNITIES):
            Community.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": i18n(en, zh),
                    "description": i18n(d_en, d_zh),
                    "color": color,
                    "sort_order": i,
                    "rules": i18n(
                        "Be kind. No ads. No personal documents.", "友善交流，禁止广告，不要发布个人证件信息。"
                    ),
                },
            )
        if Post.objects.exists():
            return
        users = {u.username: u for u in User.objects.filter(username__in=[m[0] for m in MEMBERS])}
        created = []
        for community, author, kind, title, body, (title_other, body_other) in POSTS:
            post = forum.create_post(
                users[author], community=Community.objects.get(slug=community), title=title, body=body, kind=kind
            )
            other = "en" if post.language == "zh" else "zh"
            set_human_translation(post, other, {"title": title_other, "body": body_other, "flair": post.flair})
            created.append(post)
        first = created[0]
        reply = forum.create_comment(
            users["wang_jie"],
            post=first,
            body=(
                "建议顺序：1）落地当天在机场或 Service Canada 办 SIN；2）带护照、COPR 和 SIN 去银行开户；"
                "3）有了住址证明后去 ServiceOntario 申请 OHIP。OHIP 现在没有等待期，但还是建议买一个月的私人保险过渡。"
            ),
        )
        set_human_translation(
            reply,
            "en",
            {
                "body": "Suggested order: 1) get your SIN at the airport or at Service Canada on the day you land; "
                "2) open a bank account with your passport, COPR and SIN; 3) once you have proof of address, apply "
                "for OHIP at ServiceOntario. There is no waiting period for OHIP now, but a month of private "
                "insurance to bridge the gap is still a good idea."
            },
        )
        thanks = forum.create_comment(users["li_na"], post=first, parent=reply, body="太有用了，谢谢！明天就去。")
        set_human_translation(thanks, "en", {"body": "Really helpful, thank you! I'll go tomorrow."})
        forum.accept_answer(users["li_na"], first, reply)
        deposit = forum.create_comment(
            users["zhang_hao"],
            post=created[1],
            body=(
                "安省法律规定房东最多只能收一个月房租作为押金（用作最后一个月租金）。房东可以要求你提前付更多，"
                "但不能强制。可以提供录用通知、存款证明或担保人来代替。"
            ),
        )
        set_human_translation(
            deposit,
            "en",
            {
                "body": "In Ontario a landlord can only collect one month's rent as a deposit (applied to the last "
                "month). They can ask you to pay more in advance, but they can't require it. You can offer a job "
                "offer letter, proof of savings or a guarantor instead."
            },
        )
        for voter in ("chen_yu", "zhang_hao", "li_na", "wang_jie"):
            if voter != "lin_wei":
                forum.vote(users[voter], post=created[2], value=1)

    def seed_events(self) -> None:
        from apps.events import services as events
        from apps.events.models import Event

        if Event.objects.exists():
            return
        member = User.objects.get(username="lin_wei")
        accountant = User.objects.get(username="zhang_hao")
        today = timezone.localtime().replace(minute=0, second=0, microsecond=0)
        for origin, cat, days, hour, length, t_en, t_zh, s_en, s_zh, venue, city, online, cap, price in EVENTS:
            start = (today + dt.timedelta(days=days)).replace(hour=hour)
            organizer = self.admin if origin == "official" else (member if cat == "social" else accountant)
            events.create_event(
                organizer,
                {
                    "title": i18n(t_en, t_zh),
                    "summary": i18n(s_en, s_zh),
                    "body": i18n(
                        f"{s_en}\n\nBring a friend. Questions? Reply to your confirmation email.",
                        f"{s_zh}\n\n欢迎带朋友一起来。有问题可直接回复确认邮件。",
                    ),
                    "category": cat,
                    "language": "bilingual",
                    "starts_at": start,
                    "ends_at": start + dt.timedelta(hours=length),
                    "venue_name": venue,
                    "address": "" if online else f"{venue}, {city}",
                    "city": city,
                    "is_online": online,
                    "online_url": "https://meet.example.com/coan" if online else "",
                    "capacity": cap,
                    "price_cents": price,
                    "contact_name": organizer.name,
                    "contact_email": organizer.email,
                },
            )

    def seed_shop(self) -> None:
        from apps.shop.models import Product

        for i, (slug, en, zh, cat, ful, price, stock, limit, level, d_en, d_zh, badge) in enumerate(PRODUCTS):
            Product.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": i18n(en, zh),
                    "description": i18n(d_en, d_zh),
                    "category": cat,
                    "fulfillment": ful,
                    "points_price": price,
                    "stock": stock,
                    "per_user_limit": limit,
                    "min_level": level,
                    "badge": badge,
                    "sort_weight": len(PRODUCTS) - i,
                },
            )

    def seed_mentorship(self) -> None:
        from apps.mentorship import services as mentorship

        for username, headline, edu, occupation, industry, offers, langs, city, prov, cap, zh in MENTORS:
            user = User.objects.get(username=username)
            profile, _ = mentorship.upsert_profile(
                user,
                "mentor",
                {
                    "headline": headline,
                    "education": edu,
                    "occupation": occupation,
                    "industry": industry,
                    "immigration_status": "permanent_resident",
                    "gender": "undisclosed",
                    "age_range": "25_34",
                    "city": city,
                    "province": prov,
                    "years_in_canada": 2026 - (user.arrived_year or 2020),
                    "languages": langs,
                    "offers": offers,
                    "bio": user.bio,
                    "contact_method": "wechat",
                    "contact_value": f"{username}_wx",
                    "capacity": cap,
                    "public_consent": True,
                },
            )
            bio_zh = next(m[6] for m in MEMBERS if m[0] == username)
            set_human_translation(profile, "zh", {"headline": zh[0], "occupation": zh[1], "bio": bio_zh})
        mentee = User.objects.get(username="li_na")
        profile, _ = mentorship.upsert_profile(
            mentee,
            "mentee",
            {
                "headline": "刚到多伦多，想找第一份科技行业的工作",
                "education": "master",
                "occupation": "数据分析师",
                "industry": "tech",
                "immigration_status": "permanent_resident",
                "gender": "female",
                "age_range": "25_34",
                "city": "Toronto",
                "province": "ON",
                "years_in_canada": 0,
                "languages": ["zh", "en"],
                "needs": ["resume", "interview", "networking"],
                "bio": "刚落地，希望找到数据分析相关的第一份工作。",
                "contact_method": "wechat",
                "contact_value": "li_na_wx",
                "public_consent": True,
            },
        )
        set_human_translation(
            profile,
            "en",
            {
                "headline": "New in Toronto, looking for a first job in tech",
                "occupation": "Data analyst",
                "bio": "Just landed, hoping to find a first job in data analysis.",
            },
        )
        self.seed_demo_directory()

    def seed_demo_directory(self) -> None:
        """Sample members for the public mentorship directory (demo_mentorship.json, shared with the frontend)."""
        from apps.accounts import signals as account_signals
        from apps.mentorship import services as mentorship
        from apps.mentorship.models import MentorshipProfile

        demo = json.loads((Path(__file__).parent / "demo_mentorship.json").read_text(encoding="utf-8"))
        for d in demo:
            user, created = User.objects.get_or_create(
                username=f"demo_{d['key']}",
                defaults={
                    "email": f"demo_{d['key']}@example.com",
                    "display_name": d["nickname"],
                    "avatar_preset": d["avatar"],
                    "city": d["city"],
                    "province": d["province"],
                    "preferred_language": d["lang"],
                    "email_verified_at": timezone.now(),
                },
            )
            if created:
                user.set_password("demo-password-123")
                user.save()
                account_signals.user_registered.send(sender=User, user=user)
            lang = d["lang"]
            profile, _ = mentorship.upsert_profile(
                user,
                d["role"],
                {
                    "headline": d["headline"][lang],
                    "bio": d["bio"][lang],
                    "occupation": d["occupation"][lang],
                    "education": "bachelor",
                    "industry": d["industry"],
                    "age_range": "55_plus" if d["key"] == "oldchen" else "25_34",
                    "city": d["city"],
                    "province": d["province"],
                    "years_in_canada": d["years"],
                    "languages": d["languages"],
                    "offers" if d["role"] == "mentor" else "needs": d["topics"],
                    "contact_method": "wechat",
                    "contact_value": f"demo_{d['key']}_wx",
                    "capacity": d.get("capacity", 1),
                    "public_consent": True,
                },
            )
            other = "en" if lang == "zh" else "zh"
            set_human_translation(profile, other, {f: d[f][other] for f in ("headline", "occupation", "bio")})
            # Labelled "Sample" in the directory; requests to these profiles are refused
            MentorshipProfile.objects.filter(user=user, role=d["role"]).update(
                is_sample=True, is_open=d.get("active", 0) < d.get("capacity", 1)
            )
