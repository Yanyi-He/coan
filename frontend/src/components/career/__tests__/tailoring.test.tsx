import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import messages from "../../../../messages/en.json";
import type { Fact, ReviewDetail } from "@/lib/career";
import { FactList } from "../FactList";
import { TailorDecide } from "../TailorDecide";
import { TailorExport } from "../TailorExport";
import { TailorStart } from "../TailorStart";

const JOB = "experience[1].entries[0]";
const B0 = `${JOB}.bullets[0]`;
const B1 = `${JOB}.bullets[1]`;
const B2 = `${JOB}.bullets[2]`;
const plan = {
  summary: "",
  items: [],
  attest_requests: [
    { id: "a1", requirement_id: "r1", keyword: "PostgreSQL", question: "Have you used PostgreSQL?" },
    { id: "a2", requirement_id: "r2", keyword: "Celery", question: "Have you used Celery?" },
  ],
  metric_requests: [{ id: "m1", target: B0, question: "How many clinics used it?" }],
};

function review(over: Partial<ReviewDetail> = {}): ReviewDetail {
  return {
    id: "r-1", status: "awaiting_user", phase: "tailor", lang: "en", job: null, job_title: "Backend Developer", fit: "fit", is_sample: false,
    error_code: "", created_at: "2026-12-21T12:00:00Z", expires_at: "2027-01-20T12:00:00Z", stages: [], awaiting: null,
    progress: { reviewers_done: [], hidden_text: false }, rating: null,
    tailoring: {
      available: false, can_decide: true, ready: false, selected: true, rounds_done: 1, max_rounds: 2,
      header: { name: "Morgan Sample", lines: ["morgan@example.com"] },
    },
    result: {
      resume: { bullets: { [B0]: "Built booking APIs", [B1]: "Helped with reports", [B2]: "Ordered laptops" }, hidden_chars: 0, truncated: false },
      tailored: {
        changes: [
          { id: "c1", path: B0, original: "Built booking APIs", revised: "Built booking APIs used by 14 clinics", reason: "Shows reach.", keywords: [], source: "model" },
          { id: "c2", path: B1, original: "Helped with reports", revised: "Wrote billing reports", reason: "Stronger verb.", keywords: ["PostgreSQL"], source: "model" },
        ],
        dropped: [{ path: B0, original: "Built booking APIs", revised: "Built APIs for 900 clinics", kind: "new_number", detail: "900" }],
        hidden: [B2], title_changes: [],
        audits: [{ role: "hr", verdict: "advance", summary: "Covers the must-haves.", would_probe: ["Which queue did you use?"] }],
        ats_before: 0.48, ats_after: 0.56, unplaced_keywords: ["Celery"], questions: [], entries: { [JOB]: "Developer, Pinecrest Clinics" },
      },
    },
    ...over,
  } as ReviewDetail;
}

const calls: { path: string; method: string; body: unknown }[] = [];
let reply: () => Response;
beforeEach(() => {
  calls.length = 0;
  reply = () => Response.json(review());
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return reply();
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = (node: ReactNode) =>
  render(<NextIntlClientProvider locale="en" messages={messages} timeZone="America/Toronto">{node}</NextIntlClientProvider>);
const click = (el: Element) => fireEvent.click(el);
const type = (el: Element, value: string) => fireEvent.change(el, { target: { value } });

describe("answering the chair's questions", () => {
  it("sends only what was answered, and asks for the improvement record only when ticked", async () => {
    const started = vi.fn();
    show(<TailorStart review={review()} plan={plan} where={() => "Built booking APIs"} onStart={started} />);
    const consent = screen.getByRole("checkbox") as HTMLInputElement;
    expect(consent.checked).toBe(false);
    click(within(screen.getByRole("group", { name: "Have you used PostgreSQL?" })).getByLabelText("Yes"));
    type(screen.getByPlaceholderText("Where and how did you use it?"), " Tuned slow queries ");
    click(screen.getByRole("button", { name: "Rewrite my résumé for this job" }));
    await waitFor(() => expect(started).toHaveBeenCalledOnce());
    expect(calls).toEqual([{
      path: "/api/bff/career/reviews/r-1/tailor", method: "POST",
      body: { attestations: [{ id: "a1", has: true, detail: "Tuned slow queries" }], metrics: [], allow_improvement: false },
    }]);
  });

  it("drops the note of an answer changed to no", async () => {
    const started = vi.fn();
    show(<TailorStart review={review()} plan={plan} where={() => null} onStart={started} />);
    const group = screen.getByRole("group", { name: "Have you used PostgreSQL?" });
    click(within(group).getByLabelText("Yes"));
    type(screen.getByPlaceholderText("Where and how did you use it?"), "Tuned slow queries");
    click(within(group).getByLabelText("No"));
    click(screen.getByRole("button", { name: "Rewrite my résumé for this job" }));
    await waitFor(() => expect(started).toHaveBeenCalled());
    expect(calls[0]!.body).toMatchObject({ attestations: [{ id: "a1", has: false, detail: "" }] });
  });

  it("explains a yes whose note says no, and keeps the answers", async () => {
    reply = () => Response.json({ error: { code: "validation_error", message: "", fields: { attestations: ["x"] } } }, { status: 400 });
    const started = vi.fn();
    show(<TailorStart review={review()} plan={plan} where={() => null} onStart={started} />);
    type(screen.getByLabelText(/How many clinics/), "14 clinics");
    click(screen.getByRole("button", { name: "Rewrite my résumé for this job" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/One answer says yes/);
    expect((screen.getByLabelText(/How many clinics/) as HTMLInputElement).value).toBe("14 clinics");
    expect(started).not.toHaveBeenCalled();
  });

  it("says that a failed rewrite can be tried again", () => {
    show(<TailorStart review={review({ status: "succeeded", error_code: "truth_check_failed" })} plan={plan} where={() => null} onStart={vi.fn()} />);
    expect(screen.getByRole("alert").textContent).toMatch(/did not finish.*could not be checked/);
  });
});

describe("deciding on each change", () => {
  it("applies nothing by default and saves exactly the choices made", async () => {
    const saved = vi.fn();
    show(<TailorDecide review={review()} onSaved={saved} />);
    expect(screen.getByText("0 of 2 decided")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Developer, Pinecrest Clinics" })).toBeTruthy();
    click(within(screen.getByRole("radiogroup", { name: "Built booking APIs used by 14 clinics" })).getByLabelText("Accept"));
    click(screen.getByRole("checkbox", { name: /Ordered laptops/ }));
    type(screen.getByLabelText("Contact lines, one per line"), "morgan@example.com\n\n 416 555 0142 ");
    click(screen.getByRole("button", { name: "Save and continue" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(calls[0]).toEqual({
      path: "/api/bff/career/reviews/r-1/decisions", method: "POST",
      body: {
        changes: [{ change_id: "c1", action: "accept" }], restored: [B2],
        header: { name: "Morgan Sample", lines: ["morgan@example.com", "416 555 0142"] },
      },
    });
  });

  it("starts an edit from the rewrite and treats an emptied edit as the original", async () => {
    const saved = vi.fn();
    show(<TailorDecide review={review()} onSaved={saved} />);
    click(within(screen.getByRole("radiogroup", { name: "Wrote billing reports" })).getByLabelText("Edit"));
    const box = screen.getByLabelText("Your wording") as HTMLTextAreaElement;
    expect(box.value).toBe("Wrote billing reports");
    type(box, "  ");
    click(screen.getByRole("button", { name: "Save and continue" }));
    await waitFor(() => expect(saved).toHaveBeenCalled());
    expect(calls[0]!.body).toMatchObject({ changes: [{ change_id: "c2", action: "reject" }] });
  });

  it("shows earlier decisions, warnings on own wording, and what the checks refused", () => {
    const base = review();
    show(
      <TailorDecide
        onSaved={vi.fn()}
        review={review({
          result: {
            ...base.result,
            final: {
              decisions: { changes: [{ change_id: "c1", action: "edit", text: "Built booking APIs for 80 clinics" }], restored: [] },
              texts: {}, hidden: [], accepted: 0, edited: 1, rejected: 1, pages: 1, ats: { overall: 0.5 },
              warnings: [{ change_id: "c1", kind: "new_number", detail: "80" }],
            },
          },
        })}
      />,
    );
    expect(screen.getByText("1 of 2 decided")).toBeTruthy();
    expect((screen.getByLabelText("Your wording") as HTMLTextAreaElement).value).toBe("Built booking APIs for 80 clinics");
    expect(screen.getByText(/adds “80”/)).toBeTruthy();
    expect(screen.getByText("1 rewrite turned down by our checks")).toBeTruthy();
    expect(screen.getByText(/Adds a number you did not give/)).toBeTruthy();
    expect(screen.getByText("48% → 56%")).toBeTruthy();
    expect(screen.getByText("Which queue did you use?")).toBeTruthy();
    expect(screen.getByText(/no line fits them: Celery/)).toBeTruthy();
  });
});

describe("the finished version", () => {
  const base = review();
  const done = review({
    result: {
      ...base.result,
      final: { decisions: { changes: [], restored: [] }, texts: {}, hidden: [], accepted: 1, edited: 1, rejected: 0, warnings: [], pages: 2, ats: { overall: 0.56 } },
    },
  });

  it("shows an error on the page when a file cannot be made", async () => {
    reply = () => Response.json({ error: { code: "export_failed", message: "" } }, { status: 422 });
    show(<TailorExport review={done} onChange={vi.fn()} />);
    expect(screen.getByText("56%")).toBeTruthy();
    click(screen.getByRole("button", { name: "Download PDF" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Try the other format/);
    expect(calls[0]!.path).toBe("/api/bff/career/reviews/r-1/export/pdf");
  });

  it("sends a rating", async () => {
    reply = () => new Response(null, { status: 204 });
    show(<TailorExport review={done} onChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
    click(screen.getByLabelText("4 out of 5"));
    click(screen.getByRole("button", { name: "Send" }));
    expect((await screen.findByRole("status")).textContent).toBe("Thank you.");
    expect(calls[0]!.body).toEqual({ rating: 4, comment: "" });
  });
});

describe("confirmed facts", () => {
  const fact = (id: number, over: Partial<Fact> = {}): Fact => ({ id, kind: "skill", keyword: `Skill ${id}`, question: "", about: "", text: "", source: "answer", ...over });

  it("shows a few, then all, and deletes one", async () => {
    reply = () => new Response(null, { status: 204 });
    show(<FactList initial={[1, 2, 3, 4, 5, 6].map((id) => fact(id))} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
    click(screen.getByRole("button", { name: "Show all 6" }));
    click(screen.getByRole("button", { name: "Delete: Skill 6" }));
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(5));
    expect(calls[0]).toMatchObject({ path: "/api/bff/career/facts/6", method: "DELETE" });
  });

  it("falls back to the résumé line when the question was asked in the other language", () => {
    show(<FactList initial={[fact(1, { kind: "metric", keyword: "", question: "有多少家诊所在用？", about: "Built booking APIs", text: "14 clinics" })]} />);
    expect(screen.getByText("Built booking APIs")).toBeTruthy();
    expect(screen.queryByText(/诊所/)).toBeNull();
  });
});
