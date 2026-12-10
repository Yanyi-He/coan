import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({ headers: vi.fn(async () => new Headers({ "x-request-id": "incoming-1234" })) }));
vi.mock("next/navigation", () => ({ unstable_rethrow: vi.fn() }));
vi.mock("next-intl/server", () => ({ getLocale: vi.fn(async () => "en") }));
vi.mock("../session", () => ({
  getSession: vi.fn(async () => null),
  dropSession: vi.fn(),
  updateSession: vi.fn(),
  withRefreshLock: vi.fn(),
}));

import { backend } from "../backend";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const sentHeaders = () => fetchMock.mock.calls[0]?.[1]?.headers as Record<string, string>;

describe("backend()", () => {
  it("sends identical headers on cacheable calls, so the Next.js fetch cache can hit", async () => {
    await backend("/home", { revalidate: 60, auth: false });
    const first = sentHeaders();
    fetchMock.mockClear();
    await backend("/home", { revalidate: 60, auth: false });
    expect(sentHeaders()).toEqual(first);
    expect(first["x-request-id"]).toBeUndefined();
  });

  it("forwards the request ID on per-request calls", async () => {
    await backend("/me");
    expect(sentHeaders()["x-request-id"]).toBe("incoming-1234");
  });
});
