"""Personalised first-90-days checklist (pure data + rules), exposed as an agent tool and API."""

from __future__ import annotations

from dataclasses import dataclass

HEALTH_PLANS = {
    "ON": ("OHIP", "https://www.ontario.ca/page/apply-ohip-and-get-health-card"),
    "BC": ("MSP", "https://www2.gov.bc.ca/gov/content/health/health-drug-coverage/msp"),
    "QC": ("RAMQ", "https://www.ramq.gouv.qc.ca/en"),
    "AB": ("AHCIP", "https://www.alberta.ca/ahcip"),
}


@dataclass(frozen=True)
class Task:
    key: str
    window: str  # "week1" | "month1" | "month3"
    title_en: str
    title_zh: str
    url: str = ""


def landing_checklist(province: str = "", status: str = "permanent_resident") -> list[Task]:
    plan, plan_url = HEALTH_PLANS.get(province, ("provincial health insurance", ""))
    tasks = [
        Task(
            "sin",
            "week1",
            "Apply for your Social Insurance Number (SIN)",
            "申请社会保险号（SIN）",
            "https://www.canada.ca/en/employment-social-development/services/sin.html",
        ),
        Task("phone", "week1", "Get a Canadian phone number", "办理加拿大手机号"),
        Task("bank", "week1", "Open a bank account (ask about newcomer packages)", "开设银行账户（咨询新移民优惠）"),
        Task("health", "week1", f"Apply for {plan}", f"申请省医保（{plan}）", plan_url),
        Task(
            "private_health",
            "week1",
            "Buy private health insurance if your plan has a waiting period",
            "如省医保有等待期，购买私人医疗保险过渡",
        ),
        Task(
            "settlement",
            "month1",
            "Visit a free IRCC-funded settlement agency",
            "到免费的政府资助安置机构登记",
            "https://ircc.canada.ca/english/newcomers/services/index.asp",
        ),
        Task(
            "credit",
            "month1",
            "Start building credit (secured or starter credit card, pay in full)",
            "开始建立信用记录（申请入门/抵押信用卡，按时全额还款）",
        ),
        Task("licence", "month1", "Exchange or apply for a driver's licence", "换领或申请本省驾照"),
        Task("school", "month1", "Register children with the local school board", "为孩子在本地教育局注册入学"),
        Task("language", "month3", "Book a free language assessment (LINC/CLIC)", "预约免费语言评估（LINC/CLIC）"),
        Task("credentials", "month3", "Start credential assessment for your profession", "启动学历/职业资格认证"),
        Task(
            "tax",
            "month3",
            "Learn how to file your first tax return to receive benefits",
            "了解首次报税流程，以领取各项福利",
        ),
    ]
    if status in {"study_permit", "work_permit"}:
        tasks = [t for t in tasks if t.key not in {"language"}]
        tasks.append(
            Task(
                "permit_expiry",
                "month1",
                "Put your permit expiry date in your calendar",
                "把签证/许可到期日记入日历，提前准备续签",
            )
        )
    return tasks
