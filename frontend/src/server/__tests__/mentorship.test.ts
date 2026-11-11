import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
vi.mock("@/server/backend", () => ({ backend: vi.fn() }));
import { backend } from "@/server/backend";
import { loadDirectory } from "../mentorship";

const call = vi.mocked(backend);
beforeEach(() => { call.mockReset(); vi.stubEnv("DEMO_DATA", "0"); });
afterEach(() => vi.unstubAllEnvs());

describe("directory availability", () => {
  it("keeps an outage distinct from a genuinely empty directory", async () => {
    call.mockRejectedValue(new Error("offline"));
    const page = await loadDirectory("en", { role: "mentor" });
    expect(page.unavailable).toBe(true);
    expect(page.results).toEqual([]);
    expect(page.demo).toBe(false);
  });
  it("represents an empty successful response as available", async () => {
    call.mockResolvedValueOnce({ mentors: 0, mentees: 0 }).mockResolvedValueOnce({ results: [], count: 0 });
    const page = await loadDirectory("en", { role: "mentor" });
    expect(page.unavailable).toBe(false);
    expect(page.count).toBe(0);
  });
  it("never fills an empty filter result with samples", async () => {
    vi.stubEnv("DEMO_DATA", "1");
    call.mockResolvedValueOnce({ mentors: 6, mentees: 2 }).mockResolvedValueOnce({ results: [], count: 0 });
    const page = await loadDirectory("en", { role: "mentor", q: "no-match" });
    expect(page.demo).toBe(false);
    expect(page.unavailable).toBe(false);
    expect(page.results).toEqual([]);
  });
  it("explicitly labels samples shown during an outage", async () => {
    vi.stubEnv("DEMO_DATA", "1");
    call.mockRejectedValue(new Error("offline"));
    const page = await loadDirectory("en", { role: "mentor" });
    expect(page.demo).toBe(true);
    expect(page.unavailable).toBe(true);
    expect(page.results.length).toBeGreaterThan(0);
    expect(page.results.every((person) => person.demo)).toBe(true);
  });
  it("does not discard usable member results when only statistics fail", async () => {
    call.mockRejectedValueOnce(new Error("stats offline")).mockResolvedValueOnce({ results: [], count: 4 });
    const page = await loadDirectory("en", { role: "mentor" });
    expect(page.unavailable).toBe(false);
    expect(page.counts.mentor).toBe(4);
  });
});
