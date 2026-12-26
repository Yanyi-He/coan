import { cleanup, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it } from "vitest";

import messages from "../../../../messages/en.json";
import zh from "../../../../messages/zh.json";
import { type ReviewReport as Report, uploadProblem } from "@/lib/career";
import { ReviewReport } from "../ReviewReport";

afterEach(cleanup);

const B0 = "experience[1].entries[0].bullets[0]";
const report: Report = {
  resume: { bullets: { [B0]: "Wrote SQL reports for the finance team" }, hidden_chars: 0, truncated: false },
  job: {
    title: "Data Analyst",
    family: "business",
    requirements: [
      { id: "r1", kind: "must", text: "SQL", quote: "Strong SQL skills", keywords: ["SQL"], bucket: "has", support: [B0] },
      { id: "r2", kind: "nice", text: "Tableau", quote: "Tableau is an asset", keywords: ["Tableau"], bucket: "gap", support: [] },
    ],
  },
  fit: { verdict: "stretch", must_covered: 1, must_total: 2, missing_must: [] },
  panel: {
    reviews: [
      {
        role: "hm",
        runs: 3,
        would_interview: "maybe",
        scores: [{ dimension: "impact", value: 2, spread: 2, rationale: "Duties, few outcomes.", refs: [B0] }],
        findings: [{ id: "hm-1", severity: "high", target: B0, issue: "No result.", suggestion: "Say what the report changed.", evidence_quote: "" }],
      },
    ],
    ats: { keyword_match: 0.5, skills_coverage: null, title_match: 1, section_completeness: 1, date_consistency: 1, overall: 0.72, missing_keywords: ["Tableau"] },
    writing: { findings: [{ path: B0, rule: "no_result", level: "soft", excerpt: "Wrote SQL reports for the finance team" }], score: 0.8 },
    disagreements: [{ role: "hm", dimension: "impact", spread: 2 }],
  },
  plan: {
    summary: "A reasonable match; show results.",
    items: [{ id: "p1", priority: 1, target: B0, action: "add_detail", rationale: "Add the outcome.", finding_ids: ["hm-1"] }],
    attest_requests: [{ id: "a1", requirement_id: "r2", keyword: "Tableau", question: "Have you used Tableau?" }],
    metric_requests: [],
  },
};

describe("review report", () => {
  it.each([
    ["en", messages, "age and marital status"],
    ["zh", zh, "年龄和婚姻状况"],
  ] as const)("names the removed fields in %s without their values", (locale, copy, fields) => {
    const resume = { ...report.resume!, personal: ["age", "marital"] };
    render(
      <NextIntlClientProvider locale={locale} messages={copy} timeZone="America/Toronto">
        <ReviewReport report={{ ...report, resume }} hiddenText={false} />
      </NextIntlClientProvider>,
    );
    const link = screen.getByRole("link", { name: /Job Bank|加拿大政府求职网站/ });
    expect(link.getAttribute("href")).toContain("www.jobbank.gc.ca/");
    expect(link.parentElement?.textContent).toContain(fields);
  });

  it("shows the verdict, plan, requirements, disagreement and code checks", () => {
    render(
      <NextIntlClientProvider locale="en" messages={messages} timeZone="America/Toronto">
        <ReviewReport report={report} hiddenText />
      </NextIntlClientProvider>,
    );
    expect(screen.getByText("Some gaps")).toBeTruthy();
    expect(screen.getByText("72%")).toBeTruthy();
    expect(screen.getByText("A reasonable match; show results.")).toBeTruthy();
    const plan = screen.getByRole("heading", { name: "Changes to make" }).parentElement!;
    expect(within(plan).getByText("Wrote SQL reports for the finance team")).toBeTruthy();
    expect(screen.getByText("Have you used Tableau?")).toBeTruthy();
    expect(screen.getByText("Not found")).toBeTruthy();
    expect(screen.getByText("Reviewers disagreed")).toBeTruthy();
    expect(screen.getByRole("img", { name: "Level 2 of 5" })).toBeTruthy();
    expect(screen.getByText("Not applicable")).toBeTruthy();
    expect(screen.getByText(/hidden text/)).toBeTruthy();
  });
});

describe("upload check", () => {
  it("accepts PDF and Word up to 5 MB only", () => {
    expect(uploadProblem(new File(["x"], "cv.PDF"))).toBeNull();
    expect(uploadProblem(new File(["x"], "cv.docx"))).toBeNull();
    expect(uploadProblem(new File(["x"], "cv.txt"))).toBe("type");
    expect(uploadProblem(new File([new Uint8Array(5 * 1024 * 1024 + 1)], "cv.pdf"))).toBe("size");
  });
});
