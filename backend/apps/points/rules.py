"""Point rule catalogue and level thresholds (pure Python; DB rows can override amounts)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuleSpec:
    code: str
    amount: int
    title_en: str
    title_zh: str
    daily_cap: int | None = None  # max awards per local day
    lifetime_cap: int | None = None  # max awards ever


DEFAULT_RULES: tuple[RuleSpec, ...] = (
    RuleSpec("signup", 100, "Joined COAN", "注册 COAN", lifetime_cap=1),
    RuleSpec("email_verified", 10, "Verified email", "验证邮箱", lifetime_cap=1),
    RuleSpec("profile_completed", 20, "Completed profile", "完善个人资料", lifetime_cap=1),
    RuleSpec("profile_updated", 2, "Updated profile or avatar", "修改头像或资料", daily_cap=1),
    RuleSpec("daily_checkin", 1, "Daily check-in", "每日签到", daily_cap=1),
    RuleSpec("checkin_streak_7", 10, "7-day check-in streak", "连续签到 7 天"),
    RuleSpec("post_created", 5, "Started a discussion", "发帖", daily_cap=10),
    RuleSpec("comment_created", 2, "Replied to a discussion", "回帖", daily_cap=20),
    RuleSpec("post_popular", 10, "Post reached 10 upvotes", "帖子获得 10 个赞"),
    RuleSpec("answer_accepted", 15, "Answer marked as solution", "回答被采纳"),
    RuleSpec("report_confirmed", 5, "Report confirmed by moderators", "举报被确认", daily_cap=5),
    RuleSpec("event_attended", 20, "Attended an event", "参加活动"),
    RuleSpec("event_proposed", 40, "Proposed an event", "发起活动", daily_cap=2),
    RuleSpec("event_approved", 30, "Event became official", "发起的活动被官方采纳"),
    RuleSpec("event_hosted", 100, "Hosted a successful event", "成功组织活动"),
    RuleSpec("mentor_registered", 50, "Signed up as a mentor", "报名成为 mentor", lifetime_cap=1),
    RuleSpec("mentee_registered", 20, "Signed up as a mentee", "报名成为 mentee", lifetime_cap=1),
    RuleSpec("mentorship_matched", 50, "Mentorship match", "结伴成功"),
    RuleSpec("mentorship_completed_mentor", 80, "Completed a mentorship (mentor)", "完成结伴（mentor）"),
    RuleSpec("mentorship_completed_mentee", 30, "Completed a mentorship (mentee)", "完成结伴（mentee）"),
    RuleSpec("donation_small", 20, "Donation accepted (small)", "捐赠被接收（小件）"),
    RuleSpec("donation_medium", 50, "Donation accepted (medium)", "捐赠被接收（中件）"),
    RuleSpec("donation_large", 100, "Donation accepted (large)", "捐赠被接收（大件）"),
    RuleSpec("agent_feedback", 1, "Rated an assistant answer", "评价 AI 助手回答", daily_cap=5),
    RuleSpec("referral", 30, "Invited a friend", "邀请好友", daily_cap=3),
    RuleSpec("content_violation", -20, "Content removed for a violation", "内容违规被删除"),
    # Non-earning codes used by the ledger for spending and reversals.
    RuleSpec("redemption", 0, "Redeemed in the shop", "商城兑换"),
    RuleSpec("redemption_refund", 0, "Redemption refunded", "兑换退回"),
    RuleSpec("reversal", 0, "Reversal", "冲正"),
    RuleSpec("adjustment", 0, "Manual adjustment", "人工调整"),
    RuleSpec("speaking_session", 0, "Speaking practice with a partner", "真人口语练习"),
    RuleSpec("speaking_refund", 0, "Speaking practice refunded", "口语练习退回"),
)

RULES_BY_CODE = {r.code: r for r in DEFAULT_RULES}

# (minimum lifetime points, code, english, chinese)
LEVELS: tuple[tuple[int, str, str, str], ...] = (
    (0, "newcomer", "Newcomer", "新来者"),
    (300, "settler", "Settler", "定居者"),
    (1000, "neighbour", "Neighbour", "邻里"),
    (3000, "pathfinder", "Pathfinder", "引路人"),
    (8000, "ambassador", "Maple Ambassador", "枫叶大使"),
)


def level_for(lifetime_points: int) -> str:
    current = LEVELS[0][1]
    for threshold, code, _en, _zh in LEVELS:
        if lifetime_points >= threshold:
            current = code
    return current


def next_level_threshold(lifetime_points: int) -> int | None:
    for threshold, *_ in LEVELS:
        if threshold > lifetime_points:
            return threshold
    return None


def donation_rule_for(band: str) -> str:
    return {"s": "donation_small", "m": "donation_medium", "l": "donation_large"}[band]
