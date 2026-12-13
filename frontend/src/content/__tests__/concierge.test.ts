import { describe, expect, it } from "vitest";

import { QUICK, ROUTES, matchRoutes } from "../concierge";

describe("matchRoutes", () => {
  it("matches English whole words, plurals and accents", () => {
    expect(matchRoutes("Can someone look at my Résumé?")[0]).toBe("resume");
    expect(matchRoutes("any jobs in Mississauga")[0]).toBe("jobs");
    expect(matchRoutes("looking for mentors")[0]).toBe("mentor");
    expect(matchRoutes("Volunteering on weekends")[0]).toBe("volunteerDays");
  });

  it("does not match a keyword inside another word", () => {
    expect(matchRoutes("since last week")).not.toContain("settlement"); // "sin"
    expect(matchRoutes("networking night")).not.toContain("jobs"); // "work"
  });

  it("matches Chinese anywhere in the text, in either interface", () => {
    expect(matchRoutes("我想改一下简历")[0]).toBe("resume");
    expect(matchRoutes("周末想去植树")[0]).toBe("volunteerDays");
    expect(matchRoutes("怎么办健康卡")[0]).toBe("settlement");
    expect(matchRoutes("我想找 mentor")[0]).toBe("mentor");
  });

  it("ranks the stronger match first and caps the list", () => {
    expect(matchRoutes("mock interview for a software engineer job")[0]).toBe("interview");
    expect(matchRoutes("resume jobs english mentor volunteer").length).toBe(3);
  });

  it("offers both volunteer routes, volunteer days first", () => {
    expect(matchRoutes("I want to volunteer").slice(0, 2)).toEqual(["volunteerDays", "joinTeam"]);
  });

  it("returns nothing for empty or unrelated text", () => {
    expect(matchRoutes("   ")).toEqual([]);
    expect(matchRoutes("purple elephant")).toEqual([]);
  });
});

describe("route table", () => {
  it("has unique keys, site paths and every quick button", () => {
    const keys = ROUTES.map((r) => r.key);
    expect(new Set(keys).size).toBe(keys.length);
    for (const r of ROUTES) expect(r.href.startsWith("/")).toBe(true);
    for (const q of QUICK) expect(keys).toContain(q);
  });
});
