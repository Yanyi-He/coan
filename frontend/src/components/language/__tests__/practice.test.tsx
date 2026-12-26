import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";

import en from "../../../../messages/en.json";
import zh from "../../../../messages/zh.json";
import { api } from "@/lib/api";
import { canRecognize, recognize } from "@/lib/speech";
import entries from "@/content/words.json";
import { answers, audioPath, merge, replay, schedule, spelling, topics, type Review } from "@/lib/vocabulary";
import { Coach } from "../Coach";
import { useVocabulary } from "../useVocabulary";
import { Vocabulary } from "../Vocabulary";

vi.mock("@/lib/api", () => ({ api: vi.fn() }));
vi.mock("@/lib/useSession", () => ({ useSession: () => ({ user: null, loading: false }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.resetAllMocks();
  vi.unstubAllGlobals();
});

const event: Review = { word: "branch", mode: "meaning", rating: 3, at: "2026-12-23T12:01:01.000Z", event_id: "e1" };

describe("English practice", () => {
  it("merges repeated and out-of-order reviews deterministically before scheduling", () => {
    const other = { ...event, at: "2026-12-24T12:01:01Z", event_id: "e2" };
    expect(merge([other, event], [event])).toEqual([event, other]);
    expect(replay([event, other])).toEqual(replay([other, event, event]));
    const cards = replay([event]);
    expect(schedule(cards, Date.parse(event.at)).next?.word).toBe("commit");
    expect(schedule(cards, Date.parse(event.at) + 86400000).next?.word).toBe("branch");
    const choices = answers("branch");
    expect(new Set(choices).size).toBe(4);
    expect(choices).toContain("branch");
  });

  it("has 20 complete SDE topics with distinct prompts, bilingual examples and local clips", () => {
    expect(entries).toHaveLength(1000);
    expect(topics).toHaveLength(20);
    expect(new Set(entries.map((r) => spelling(r.word))).size).toBe(1000);
    expect(new Set(entries.map((r) => r.sense.zh)).size).toBe(1000);
    expect(new Set(entries.map((r) => audioPath(r.word, "us"))).size).toBe(1000);
    for (const topic of topics) {
      expect(en.words.topics).toHaveProperty(topic);
      expect(zh.words.topics).toHaveProperty(topic);
      const pool = entries.filter((r) => r.topic === topic);
      expect(pool).toHaveLength(50);
      expect(answers(pool[0]!.word).every((word) => pool.some((r) => r.word === word))).toBe(true);
    }
    for (const r of entries) {
      expect(r.example.en).toContain(r.word);
      expect(r.example.zh).toMatch(/[\u4e00-\u9fff]/);
      expect(r.sense.en.toLowerCase()).not.toMatch(new RegExp("\\b" + r.word.toLowerCase() + "\\b"));
      expect(r.uk && r.us).toBeTruthy();
    }
    expect(audioPath("API gateway", "uk")).toBe("/words/uk/api-gateway.mp3");
    expect(spelling(" End‑to‑end   TEST ")).toBe("end-to-end test");
    const scoped = schedule(replay([event]), Date.now(), "api");
    expect(scoped).toMatchObject({ total: 50, studied: 0, due: 0, fresh: 50, next: { word: "API" } });
  });

  it("isolates a topic, accepts acronyms and keeps progress when returning to all topics", async () => {
    render(<NextIntlClientProvider locale="en" messages={en}><Vocabulary /></NextIntlClientProvider>);
    fireEvent.change(await screen.findByLabelText("Topic"), { target: { value: "api" } });
    fireEvent.click(screen.getByText("Spell the word"));
    fireEvent.change(screen.getByLabelText(en.words.type), { target: { value: "api" } });
    fireEvent.click(screen.getByText("Check spelling"));
    expect(screen.getByText(en.words.correct)).toBeTruthy();
    fireEvent.click(screen.getByText("Good"));
    expect(screen.getByText("1 of 50 terms studied")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "all" } });
    expect(screen.getByText("1 of 1,000 terms studied")).toBeTruthy();
    expect(screen.getByText("提交记录")).toBeTruthy();
  });

  it("syncs 1,000 offline reviews in batches without resending unchanged cards", async () => {
    const reviews = entries.map(({ word }, i) => ({ ...event, word, event_id: String(i) }));
    localStorage.setItem("coan.words.sde.v1.guest", JSON.stringify(reviews));
    const mock = vi.mocked(api);
    mock.mockResolvedValueOnce([]);
    for (let i = 0; i < reviews.length; i += 250) mock.mockResolvedValueOnce(reviews.slice(i, i + 250));
    const user = renderHook(() => useVocabulary(10));
    await waitFor(() => expect(user.result.current.state).toBe("synced"), { timeout: 5000 });
    expect(mock).toHaveBeenCalledTimes(5);
    for (const call of mock.mock.calls.slice(1)) {
      const payload = call[1]?.json as { cards: unknown[]; events: unknown[] };
      expect(payload.cards).toHaveLength(250);
      expect(payload.events).toHaveLength(250);
    }
    mock.mockResolvedValueOnce([event]);
    act(() => { user.result.current.record(event); });
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(6));
    expect(mock).toHaveBeenLastCalledWith("/language/words?member=10&changed=1", expect.objectContaining({
      json: { events: [event], cards: [expect.objectContaining({ word: "branch" })] },
    }));
  });

  it("claims guest reviews only once and retries offline on reconnect", async () => {
    const mock = vi.mocked(api);
    const guest = renderHook(() => useVocabulary(null));
    act(() => {
      guest.result.current.record(event);
    });
    guest.unmount();
    mock.mockRejectedValueOnce(new Error("offline"));
    const user = renderHook(() => useVocabulary(10));
    await waitFor(() => expect(user.result.current.state).toBe("offline"));
    expect(user.result.current.events).toEqual([event]);
    const other = { ...event, event_id: "e2", word: "cache" };
    mock.mockResolvedValueOnce([other]).mockResolvedValueOnce([event, other]);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    await waitFor(() => expect(user.result.current.state).toBe("synced"));
    expect(user.result.current.events).toHaveLength(2);
    expect(mock).toHaveBeenLastCalledWith(
      "/language/words?member=10&changed=1",
      expect.objectContaining({
        method: "POST",
        json: expect.objectContaining({ events: [event] }),
      }),
    );
    user.unmount();
    mock.mockResolvedValueOnce([]);
    const another = renderHook(() => useVocabulary(11));
    await waitFor(() => expect(another.result.current.state).toBe("synced"));
    expect(another.result.current.events).toEqual([]);
  });

  it("offers typing when the browser only supports remote recognition", async () => {
    const start = vi.fn();
    vi.stubGlobal(
      "SpeechRecognition",
      class {
        start = start;
      },
    );
    expect(await canRecognize()).toBe(false);
    expect(() => recognize(vi.fn(), vi.fn())).toThrow();
    expect(start).not.toHaveBeenCalled();
  });

  it("starts recognition only with processLocally enabled", async () => {
    const result = vi.fn();
    vi.stubGlobal(
      "SpeechRecognition",
      class {
        processLocally = false;
        onresult = vi.fn();
        static available = async () => "available";
        start() {
          expect(this.processLocally).toBe(true);
          this.onresult({ results: [[{ transcript: "Hello" }]] });
        }
      },
    );
    expect(await canRecognize()).toBe(true);
    recognize(result, vi.fn());
    expect(result).toHaveBeenCalledWith("Hello");
  });

  it("lets a visitor choose a goal before signing in", () => {
    render(
      <NextIntlClientProvider locale="zh" messages={zh}>
        <Coach />
      </NextIntlClientProvider>,
    );
    fireEvent.click(screen.getByText("银行开户"));
    expect(screen.getByText(zh.practice.goals.bank)).toBeTruthy();
    expect(screen.getByText("登录练习").getAttribute("href")).toContain("/login");
    expect(api).not.toHaveBeenCalled();
  });

  it("reveals audio and examples after answering and records spelling practice", async () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <Vocabulary />
      </NextIntlClientProvider>,
    );
    fireEvent.click(await screen.findByText("Spell the word"));
    fireEvent.change(screen.getByLabelText(en.words.type), { target: { value: "Commit" } });
    fireEvent.click(screen.getByText("Check spelling"));
    expect(screen.getByText(en.words.correct)).toBeTruthy();
    expect(screen.getByText(/Revert the last commit/)).toBeTruthy();
    fireEvent.click(screen.getByText("Good"));
    expect(screen.getByText("1 of 1,000 terms studied")).toBeTruthy();
    expect(localStorage.getItem("coan.words.sde.v1.guest")).toContain("spelling");
  });
});
