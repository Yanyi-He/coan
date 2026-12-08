"""Bilingual transactional email rendering.

Each email has one text template containing both languages behind
``{% if lang == "zh" %}``; the HTML part wraps that text in a branded layout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

SUBJECTS: dict[str, dict[str, str]] = {
    "verify_email": {"en": "Confirm your email for COAN", "zh": "请验证你的 COAN 邮箱"},
    "password_reset": {"en": "Reset your COAN password", "zh": "重置你的 COAN 密码"},
    "event_registration": {"en": "You're registered: {title}", "zh": "报名成功：{title}"},
    "event_waitlisted": {"en": "You're on the waitlist: {title}", "zh": "已加入候补：{title}"},
    "event_promoted": {"en": "A spot opened up: {title}", "zh": "候补转正：{title}"},
    "event_reminder": {"en": "Tomorrow: {title}", "zh": "活动提醒：{title}"},
    "event_cancelled": {"en": "Event cancelled: {title}", "zh": "活动取消：{title}"},
    "event_approved": {"en": "Your event is now an official COAN event", "zh": "你发起的活动已成为 COAN 官方活动"},
    "mentorship_matched": {"en": "You have a new mentorship match", "zh": "结伴成功"},
    "redemption_placed": {"en": "Order received: {product}", "zh": "兑换订单已提交：{product}"},
    "donation_accepted": {"en": "Thank you for your donation", "zh": "感谢你的捐赠"},
    "volunteer_received": {"en": "We received your volunteer application", "zh": "我们已收到你的志愿者申请"},
    "volunteer_new_application": {"en": "New volunteer application: {name}", "zh": "新的志愿者申请：{name}"},
    "contact_received": {"en": "We received your message", "zh": "我们已收到你的留言"},
    "contact_new_message": {"en": "New contact message: {name}", "zh": "新的联系留言：{name}"},
    "speaking_new_request": {"en": "New speaking practice request #{id}", "zh": "新的口语练习申请 #{id}"},
    "speaking_matched": {"en": "Your speaking partner is confirmed", "zh": "你的口语练习伙伴已安排好"},
    "speaking_expired": {"en": "Your speaking practice request has expired", "zh": "你的口语练习申请已过期"},
    "newsletter_confirm": {"en": "Confirm your COAN newsletter subscription", "zh": "请确认订阅 COAN 月报"},
    "newsletter_issue": {"en": "{subject}", "zh": "{subject}"},
}


@dataclass
class Attachment:
    filename: str
    content: bytes | str
    mimetype: str


@dataclass
class EmailMessage:
    template: str
    to: list[str]
    lang: str = "en"
    context: dict[str, Any] = field(default_factory=dict)
    attachments: list[Attachment] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)


def render(message: EmailMessage) -> EmailMultiAlternatives:
    lang = "zh" if message.lang.startswith("zh") else "en"
    ctx = {"lang": lang, "site_url": settings.SITE_URL, **message.context}
    subject = SUBJECTS[message.template][lang].format(**{k: v for k, v in ctx.items() if isinstance(v, str)})
    text = render_to_string(f"emails/{message.template}.txt", ctx).strip()
    html = render_to_string("emails/base.html", {**ctx, "body_text": text, "subject": subject})
    email = EmailMultiAlternatives(subject=subject, body=text, to=message.to, headers=message.headers or None)
    email.attach_alternative(html, "text/html")
    for att in message.attachments:
        email.attach(att.filename, att.content, att.mimetype)
    return email


def send(message: EmailMessage) -> int:
    return render(message).send(fail_silently=False)
