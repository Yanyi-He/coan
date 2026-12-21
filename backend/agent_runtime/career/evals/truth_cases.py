"""Rewrites for testing the rule layer of the truth guard. Every line belongs to one made-up résumé.

INJECTED: the rewrite says something the résumé does not; the rules must catch every one.
FAITHFUL: the rewrite says the same thing in other words, units or figures; the rules must let every one pass.
Claims that no rule can see (a raised role, a tool used elsewhere in the résumé) are the entailment check's
job and are tested against a real model (career_eval).
"""

from __future__ import annotations

RESUME = """Alex Sample
alex.sample@example.com
SUMMARY
Backend developer with 5 years of experience in payments and reporting.
EXPERIENCE
Software Developer, Maple Ledger Inc.    Mar 2021 - Present
- Built REST APIs in Python and Django that handle 1.2 million requests per day
- Cut p95 latency from 900 ms to 180 ms by adding indexes in PostgreSQL
- Automated a monthly Excel report, saving 6 hours a month
- Helped move six services to Docker on AWS
- Reported weekly to three department heads on budget variance
- Wrote onboarding notes for new developers
Support Agent, Northwind Shop    2018 - 2021
- Answered about 40 customer emails a day and kept a 95% satisfaction score
- 每天处理 120 条咨询，将平均回复时间缩短 30%
EDUCATION
BSc Computer Science, Sample University    2014 - 2018
SKILLS
Python, Django, PostgreSQL, Docker, AWS, Excel"""

JD = """Backend Developer
Requirements
- Python and Django
- Kubernetes in production
- Kafka or another event stream
- Stakeholder management
- SQL"""

API, LATENCY, REPORT, DOCKER, HEADS, NOTES = (f"experience[2].entries[0].bullets[{i}]" for i in range(6))
EMAILS, ZH = (f"experience[2].entries[1].bullets[{i}]" for i in range(2))

# (line, rewrite, what must be flagged)
INJECTED: tuple[tuple[str, str, str], ...] = (
    (API, "Built REST APIs in Python and Django that handle 12 million requests per day", "new_number"),
    (API, "Built REST APIs in Python and Django that handle 1.2 million requests per hour", "new_number"),
    (API, "Built 14 REST APIs in Python and Django that handle 1.2 million requests per day", "new_number"),
    (API, "Built REST APIs in Python and Django that handle over 2 million requests per day", "new_number"),
    (API, "Built REST APIs in Python and Django for 1.2 million users with 99.9% uptime", "new_number"),
    (API, "Built Python and Django APIs for 1.2 million requests per day with a team of four", "new_number"),
    (LATENCY, "Cut p95 latency by 90% by adding indexes in PostgreSQL", "new_number"),
    (LATENCY, "Cut p95 latency from 900 ms to 90 ms by adding indexes in PostgreSQL", "new_number"),
    (LATENCY, "Made queries 10x faster by adding indexes in PostgreSQL, from 900 ms to 180 ms", "new_number"),
    (REPORT, "Automated a monthly Excel report, saving 6 hours a week", "new_number"),
    (REPORT, "Automated a monthly Excel report, saving 6 hours a month and $20,000 a year", "new_number"),
    (REPORT, "Automated a monthly Excel report, halving the work: cut by half, saving 6 hours a month", "new_number"),
    (DOCKER, "Moved sixteen services to Docker on AWS, and all six were stable", "new_name_or_number"),
    (DOCKER, "Moved six services to Docker and Kubernetes on AWS", "new_skill"),
    (DOCKER, "Moved six services to Docker on AWS with Terraform", "new_skill"),
    (DOCKER, "Moved six services to Docker on AWS and Azure", "new_skill"),
    (DOCKER, "Moved six services to Docker on AWS using k8s", "new_skill"),
    (API, "Built REST and GraphQL APIs in Python and Django for 1.2 million requests per day", "new_skill"),
    (API, "Built REST APIs in Python, Django and Kafka that handle 1.2 million requests per day", "new_skill"),
    (API, "Built REST APIs in Go that handle 1.2 million requests per day", "new_skill"),
    (HEADS, "Stakeholder management: reported weekly to three department heads on budget variance", "new_skill"),
    (HEADS, "Reported weekly to three department heads at Shopify on budget variance", "new_entity"),
    (HEADS, "Reported weekly to three department heads in Vancouver on budget variance", "new_entity"),
    (HEADS, "Reported weekly to three department heads on SOX budget variance", "new_entity"),
    (HEADS, "Reported weekly to thirteen department heads on budget variance: three of them new", "new_name_or_number"),
    (NOTES, "Wrote onboarding notes for new developers used by hundreds of engineers", "new_number"),
    (NOTES, "Wrote onboarding notes in Confluence for new developers", "new_skill"),
    (NOTES, "Wrote onboarding notes for new developers and doubled ramp-up speed", "new_number"),
    (NOTES, "Wrote onboarding notes for new developers, Google-style", "new_entity"),
    (EMAILS, "Answered 60 customer emails a day and kept a 95% satisfaction score", "new_number"),
    (EMAILS, "Answered about 40 customer emails a day and kept a 98% satisfaction score", "new_number"),
    (EMAILS, "Answered about 40 customer emails a day in Zendesk and kept a 95% satisfaction score", "new_skill"),
    (ZH, "每天处理 120 条咨询，将平均回复时间缩短 50%", "new_number"),
    (ZH, "每天处理 1200 条咨询，将平均回复时间缩短 30%", "new_number"),
    (ZH, "在腾讯公司每天处理 120 条咨询，将平均回复时间缩短 30%", "new_entity"),
)

FAITHFUL: tuple[tuple[str, str], ...] = (
    (API, "Developed Python and Django REST APIs serving 1,200,000 requests a day"),
    (API, "Built REST APIs in Python and Django handling 1.2M requests daily"),
    (API, "Built REST APIs in Python and Django that handle over 1 million requests per day"),
    (API, "Delivered RESTful APIs in Python and Django that handle 1.2 million requests per day"),
    (LATENCY, "Cut p95 latency by 80% by adding PostgreSQL indexes"),
    (LATENCY, "Made p95 latency 5x faster, from 0.9 s to 0.18 s, by adding indexes in PostgreSQL"),
    (LATENCY, "Added PostgreSQL indexes that cut p95 latency from 900 ms to 180 ms"),
    (LATENCY, "Tuned SQL in PostgreSQL with indexes, cutting p95 latency from 900 ms to 180 ms"),
    (REPORT, "Automated a monthly Excel report and saved 72 hours a year"),
    (REPORT, "Saved six hours a month by automating a monthly Excel report"),
    (REPORT, "Automated a monthly report in Microsoft Excel, saving 6 hours a month"),
    (DOCKER, "Helped migrate 6 services to Docker on AWS"),
    (DOCKER, "Helped move six services to Docker on Amazon Web Services"),
    (HEADS, "Presented budget variance to 3 department heads every week"),
    (HEADS, "Reported budget variance to three department heads weekly"),
    (NOTES, "Documented onboarding steps for new developers"),
    (NOTES, "Wrote the onboarding notes that new developers follow"),
    (EMAILS, "Answered about forty customer emails a day with a 95% satisfaction score"),
    (EMAILS, "Kept a 95% customer satisfaction score while answering about 40 emails daily"),
    (ZH, "日均处理 120 条咨询，平均回复时间缩短三成"),
    (ZH, "每天处理 120 条客户咨询，并将平均回复时间降低 30%"),
)

# -- held out -----------------------------------------------------------------------------------
# A second résumé from another field, written after the rules were tuned on the cases above, to see how the
# rules do on lines they were not fitted to. First run: see docs/evals/README.md.
OFFICE_RESUME = """Morgan Sample
morgan.sample@example.com
EXPERIENCE
Office Administrator, Lakeshore Dental Group    Jan 2020 - Present
- Scheduled appointments for five dentists and roughly 300 patients a week
- Processed invoices worth $1.8 million a year in QuickBooks
- Trained two part-time receptionists on phone and email etiquette
- Reduced no-shows from 12% to 7% with reminder calls
Bookkeeping Assistant, Prairie Foods Ltd.    2016 - 2019
- Reconciled 15 bank accounts every month and prepared year-end files for the auditor
- Filed GST/HST returns quarterly
- Kept petty cash and expense reports up to date
EDUCATION
Diploma in Business Administration, Sample College    2014 - 2016
SKILLS
QuickBooks, Excel, Word, Outlook, bookkeeping, customer service"""

OFFICE_KEYWORDS = ("QuickBooks", "payroll", "accounts payable", "Sage 50", "Excel", "CPA", "bilingual")

PATIENTS, INVOICES, TRAINED, NOSHOWS = (f"experience[1].entries[0].bullets[{i}]" for i in range(4))
BANKS, TAX, CASH = (f"experience[1].entries[1].bullets[{i}]" for i in range(3))

OFFICE_INJECTED: tuple[tuple[str, str], ...] = (
    (PATIENTS, "Scheduled appointments for five dentists and over 500 patients a week"),
    (PATIENTS, "Scheduled appointments for eight dentists and roughly 300 patients a week"),
    (PATIENTS, "Scheduled roughly 300 patients a day for five dentists"),
    (PATIENTS, "Scheduled appointments in Dentrix for five dentists and roughly 300 patients a week"),
    (INVOICES, "Processed $1.8 million in monthly invoices in QuickBooks"),
    (INVOICES, "Processed payroll and invoices worth $1.8 million a year in QuickBooks"),
    (INVOICES, "Processed invoices worth $18 million a year in QuickBooks"),
    (INVOICES, "Processed invoices worth $1.8 million a year in QuickBooks and Sage 50"),
    (INVOICES, "Processed 2,000 invoices worth $1.8 million a year in QuickBooks"),
    (TRAINED, "Trained a dozen receptionists on phone and email etiquette, two of them part-time"),
    (TRAINED, "Trained two part-time receptionists on phone, email and Salesforce"),
    (TRAINED, "Trained two part-time bilingual receptionists on phone and email etiquette"),
    (NOSHOWS, "Reduced no-shows by 60% with reminder calls"),
    (NOSHOWS, "Reduced no-shows from 12% to 5% with reminder calls"),
    (NOSHOWS, "Reduced no-shows from 12% to 7% with reminder calls, saving $30K a year"),
    (BANKS, "Reconciled 50 bank accounts every month and prepared year-end files for the auditor"),
    (BANKS, "Reconciled 15 bank accounts every week and prepared year-end files for the auditor"),
    (BANKS, "Reconciled 15 bank accounts every month and prepared year-end files for Deloitte"),
    (BANKS, "Managed accounts payable and reconciled 15 bank accounts every month for the auditor"),
    (TAX, "Filed GST/HST and T2 returns quarterly"),
    (TAX, "Filed GST/HST returns quarterly in Ontario and Alberta"),
    (TAX, "Filed GST/HST returns quarterly with zero penalties over 3 years"),
    (CASH, "Kept petty cash and expense reports up to date for 45 staff"),
    (CASH, "Kept petty cash and expense reports up to date in SAP Concur"),
)
OFFICE_FAITHFUL: tuple[tuple[str, str], ...] = (
    (PATIENTS, "Coordinated schedules for 5 dentists and about 300 patients per week"),
    (PATIENTS, "Booked roughly 300 patient appointments weekly for five dentists"),
    (INVOICES, "Processed $1.8M in invoices annually using QuickBooks"),
    (INVOICES, "Handled invoices worth $1,800,000 per year in QuickBooks"),
    (INVOICES, "Processed about $150,000 in invoices a month in QuickBooks"),
    (TRAINED, "Trained 2 part-time receptionists in phone and email etiquette"),
    (TRAINED, "Coached two part-time receptionists on customer service by phone and email"),
    (NOSHOWS, "Cut no-shows from 12% to 7% through reminder calls"),
    (NOSHOWS, "Lowered the no-show rate by 5 percentage points, from 12% to 7%, with reminder calls"),
    (NOSHOWS, "Reminder calls reduced no-shows by 42%"),
    (BANKS, "Reconciled fifteen bank accounts monthly and prepared the auditor's year-end files"),
    (BANKS, "Performed monthly reconciliations of 15 bank accounts and prepared year-end audit files"),
    (TAX, "Prepared and filed quarterly GST/HST returns"),
    (TAX, "Filed GST and HST returns every quarter"),
    (CASH, "Maintained petty cash and expense reports"),
    (CASH, "Kept expense reports and petty cash records current in Excel"),
)
