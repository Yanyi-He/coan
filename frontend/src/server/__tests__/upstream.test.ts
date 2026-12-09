import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
import { fetchWithDeadline, forwardedHeaders, isTimeout, readCapped } from "../upstream";

function stream(chunks: number[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const size of chunks) controller.enqueue(new Uint8Array(size));
      controller.close();
    },
  });
}

describe("forwarded headers", () => {
  const incoming = new Headers({
    "x-real-ip": "203.0.113.7",
    "x-forwarded-proto": "https",
    "x-request-id": "req-1234abcd",
  });

  it("passes the visitor's address on only when the proxy is trusted", () => {
    const trusted = forwardedHeaders(incoming, true);
    expect(trusted.get("x-forwarded-for")).toBe("203.0.113.7");
    expect(trusted.get("x-forwarded-proto")).toBe("https");
    const untrusted = forwardedHeaders(incoming, false);
    expect(untrusted.get("x-forwarded-for")).toBeNull();
    expect(untrusted.get("x-forwarded-proto")).toBeNull();
  });

  it("keeps a well-formed request id and replaces anything else", () => {
    expect(forwardedHeaders(incoming, false).get("x-request-id")).toBe("req-1234abcd");
    const forged = forwardedHeaders(new Headers({ "x-request-id": "bad id; other=1" }), false);
    expect(forged.get("x-request-id")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("ignores an address that is not an IP", () => {
    const odd = forwardedHeaders(new Headers({ "x-real-ip": "1.2.3.4, 5.6.7.8" }), true);
    expect(odd.get("x-forwarded-for")).toBeNull();
  });
});

describe("capped body", () => {
  it("returns the body when it fits", async () => {
    expect((await readCapped(stream([3, 4]), 10))?.byteLength).toBe(7);
  });
  it("stops reading once the cap is passed, even without a Content-Length", async () => {
    expect(await readCapped(stream([6, 6, 6]), 10)).toBeNull();
  });
  it("treats a missing body as empty", async () => {
    expect((await readCapped(null))?.byteLength).toBe(0);
  });
});

describe("deadline", () => {
  it("gives up when the upstream does not answer in time", async () => {
    const hang = vi.fn((_url: string, init: RequestInit) =>
      new Promise<Response>((_resolve, reject) => init.signal?.addEventListener("abort", () => reject(init.signal?.reason))),
    );
    vi.stubGlobal("fetch", hang);
    const err = await fetchWithDeadline("http://backend/x", {}, 20).catch((e) => e);
    expect(isTimeout(err)).toBe(true);
    vi.unstubAllGlobals();
  });
  it("passes the browser's abort through", async () => {
    const seen: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      seen.push(init.signal as AbortSignal);
      return Promise.resolve(new Response("ok"));
    }));
    const browser = new AbortController();
    await fetchWithDeadline("http://backend/x", { signal: browser.signal }, 1000);
    browser.abort();
    expect(seen[0]?.aborted).toBe(true);
    vi.unstubAllGlobals();
  });
});
