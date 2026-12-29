import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import messages from "../../../../messages/en.json";
import zhMessages from "../../../../messages/zh.json";
import type { JobCard as Job, JobSummary } from "@/lib/types";
import { JobCard } from "../JobCard";
import { JobsModule } from "../JobsModule";

vi.mock("@/i18n/navigation", () => ({ Link: (props: ComponentProps<"a">) => <a {...props} /> }));
afterEach(cleanup);

const job = (id: number, title: string, extra: Partial<Job> = {}): Job => ({
  id, title, title_lang: "en", company: "Acme", location: "Toronto, ON", city: "Toronto", province: "ON", country: "CA",
  remote: "hybrid", category: "it", employment_type: "", posted_at: "2026-11-18T12:00:00Z",
  url: `https://jobs.example.test/${id}`, source: { key: "greenhouse-acme", kind: "greenhouse", label: "Greenhouse" }, ...extra,
});

const summary: JobSummary = {
  updated_at: "2026-11-18T15:00:00Z",
  total: 3,
  categories: [
    { key: "it", count: 2, latest: [job(1, "Software Engineer"), job(2, "Data Analyst")] },
    { key: "engineering", count: 0, latest: [] },
    { key: "business", count: 1, latest: [job(3, "Financial Analyst", { category: "business" })] },
    { key: "admin", count: 0, latest: [] },
    { key: "other", count: 0, latest: [] },
  ],
};

const mount = (ui: React.ReactNode) =>
  render(<NextIntlClientProvider locale="en" messages={messages} timeZone="America/Toronto">{ui}</NextIntlClientProvider>);

describe("latest jobs", () => {
  it("shows an unavailable state with the retry control when the API failed", () => {
    mount(<JobsModule summary={null} retry={<button type="button">Retry</button>} />);
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Retry" })).toBeTruthy();
    expect(screen.queryByRole("tablist")).toBeNull();
  });

  it("says when nothing has been collected yet", () => {
    mount(<JobsModule summary={{ updated_at: null, total: 0, categories: [] }} />);
    expect(screen.getByText(messages.employment.jobs.noneYet)).toBeTruthy();
  });

  it("switches categories with clicks and arrow keys, and shows an empty category", () => {
    mount(<JobsModule summary={summary} />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(5);
    expect(tabs[0]!.getAttribute("aria-selected")).toBe("true");
    expect(within(screen.getByRole("tabpanel")).getAllByRole("article")).toHaveLength(2);

    fireEvent.keyDown(tabs[0]!, { key: "ArrowRight" });
    expect(tabs[1]!.getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(tabs[1]);
    expect(screen.getByText(messages.employment.jobs.empty)).toBeTruthy();

    fireEvent.keyDown(tabs[1]!, { key: "End" });
    expect(tabs[4]!.getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(tabs[4]!, { key: "ArrowRight" });
    expect(tabs[0]!.getAttribute("aria-selected")).toBe("true");

    fireEvent.click(tabs[2]!);
    expect(within(screen.getByRole("tabpanel")).getByText("Financial Analyst")).toBeTruthy();
  });

  it("only one tab is in the tab order", () => {
    mount(<JobsModule summary={summary} />);
    expect(screen.getAllByRole("tab").filter((t) => t.tabIndex === 0)).toHaveLength(1);
  });
});

describe("job card", () => {
  it("marks an untranslated employer title on a Chinese listing and respects an available translation", () => {
    const card = (title: string, title_lang: Job["title_lang"]) => (
      <NextIntlClientProvider locale="zh" messages={zhMessages} timeZone="America/Toronto">
        <JobCard job={job(7, title, { title_lang })} />
      </NextIntlClientProvider>
    );
    const { rerender } = render(card("Software Engineer", "en"));
    const original = screen.getByText("Software Engineer");
    expect(original.getAttribute("lang")).toBe("en");
    expect(original.getAttribute("translate")).toBe("no");
    rerender(card("软件工程师", "zh"));
    expect(screen.getByText("软件工程师").hasAttribute("lang")).toBe(false);
  });

  it("opens the employer's posting in a new tab and links the review to this job", () => {
    mount(<JobCard job={job(7, "Software Engineer")} />);
    const out = screen.getByRole("link", { name: /Software Engineer/ });
    expect(out.getAttribute("href")).toBe("https://jobs.example.test/7");
    expect(out.getAttribute("target")).toBe("_blank");
    expect(out.getAttribute("rel")).toContain("noopener");
    expect(screen.getByRole("link", { name: messages.employment.jobs.review }).getAttribute("href")).toBe("/assistant/career?job=7");
    expect(screen.getByText("Toronto, ON · Hybrid")).toBeTruthy();
  });

  it("links aggregator listings to their source as the terms require", () => {
    mount(<JobCard job={job(8, "Clerk", { source: { key: "adzuna-ca", kind: "adzuna", label: "Adzuna", attribution_url: "https://www.adzuna.ca" } })} />);
    expect(screen.getByRole("link", { name: "Adzuna" }).getAttribute("href")).toBe("https://www.adzuna.ca");
  });
});
