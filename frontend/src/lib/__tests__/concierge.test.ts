import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { askConcierge, hasPass, keywordAnswer } from "../concierge";

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe("askConcierge", () => {
  const send = vi.fn<typeof fetch>();
  const sentBody = (n = 0) => JSON.parse(String(send.mock.calls[n]![1]!.body)) as Record<string, unknown>;

  beforeEach(() => {
    sessionStorage.clear();
    send.mockReset();
    vi.stubGlobal("fetch", send);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows the model's words and only pages it knows", async () => {
    send.mockResolvedValue(
      reply({ mode: "model", reply: "Try a review.", routes: ["resume", "https://x.example"], handoff_settlement: false }),
    );
    expect(await askConcierge("cv", [], null)).toEqual({ text: "Try a review.", kind: "matched", routes: ["resume"], handoff: false });
  });

  it("sends the last three questions, then the pass instead of a new check", async () => {
    send.mockImplementation(async () =>
      reply({ mode: "model", reply: "ok", routes: [], handoff_settlement: false, pass: "signed" }),
    );
    await askConcierge("now", ["1", "2", "3", "4"], "token-1");
    expect(sentBody()).toEqual({ question: "now", previous: ["2", "3", "4"], turnstile_token: "token-1" });
    expect(hasPass()).toBe(true);
    await askConcierge("again", [], null);
    expect(sentBody(1)).toEqual({ question: "again", previous: [], pass: "signed" });
  });

  it("falls back to keywords when the model cannot answer", async () => {
    send.mockResolvedValue(reply({ mode: "keywords", reason: "daily_limit" }));
    expect(await askConcierge("resume", [], null)).toEqual({ text: null, kind: "limit", routes: ["resume"], handoff: false });
    send.mockResolvedValue(reply({ error: { code: "throttled", message: "" } }, 429));
    expect((await askConcierge("resume", [], null)).kind).toBe("limit");
    send.mockRejectedValue(new TypeError("network"));
    expect((await askConcierge("resume", [], null)).kind).toBe("matched");
  });

  it("drops a pass the server no longer accepts", async () => {
    sessionStorage.setItem("coan:concierge-pass", "old");
    send.mockResolvedValue(reply({ error: { code: "challenge_required", message: "" } }, 400));
    expect((await askConcierge("resume", [], null)).routes).toEqual(["resume"]);
    expect(hasPass()).toBe(false);
  });
});

describe("keywordAnswer", () => {
  it("hands settling-in and unmatched questions to the advisor", () => {
    expect(keywordAnswer("how do I get a health card")).toMatchObject({ kind: "settlement", handoff: true });
    expect(keywordAnswer("purple elephant")).toEqual({ text: null, kind: "none", routes: ["contact"], handoff: true });
  });
});
