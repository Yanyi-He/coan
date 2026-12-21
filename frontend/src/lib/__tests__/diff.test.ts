import { describe, expect, it } from "vitest";

import { diffWords, sideOf } from "../diff";

const text = (parts: { text: string }[]) => parts.map((p) => p.text).join("");
const marked = (before: string, after: string) => {
  const parts = diffWords(before, after);
  return {
    before: sideOf(parts, "before").filter((p) => p.kind === "del").map((p) => p.text.trim()),
    after: sideOf(parts, "after").filter((p) => p.kind === "add").map((p) => p.text.trim()),
  };
};

describe("word difference", () => {
  it("marks only what changed, on each side", () => {
    expect(marked("Responsible for deploying the booking service to AWS", "Deployed the booking service to AWS with Docker")).toEqual({
      before: ["Responsible for deploying"],
      after: ["Deployed", "with Docker"],
    });
  });

  it("gives back both lines unchanged", () => {
    const before = "Built C++ and Node.js tools; cut p95 by 30%";
    const after = "Built C++ tools that cut p95 latency by 30%";
    const parts = diffWords(before, after);
    expect(text(sideOf(parts, "before"))).toBe(before);
    expect(text(sideOf(parts, "after"))).toBe(after);
  });

  it("treats terms with punctuation and numbers as one word", () => {
    expect(marked("Used Node.js for 1,200 stores", "Used Next.js for 1,250 stores")).toEqual({
      before: ["Node.js", "1,200"],
      after: ["Next.js", "1,250"],
    });
  });

  it("compares Chinese character by character", () => {
    expect(marked("负责销售看板", "搭建销售看板")).toEqual({ before: ["负责"], after: ["搭建"] });
  });

  it("leaves a line that shares almost nothing unmarked", () => {
    expect(marked("Answered questions from staff", "Wrote the onboarding guide")).toEqual({ before: [], after: [] });
  });

  it("handles an empty side", () => {
    expect(diffWords("", "New line")).toEqual([{ text: "New line", kind: "add" }]);
    expect(diffWords("", "")).toEqual([]);
  });
});
