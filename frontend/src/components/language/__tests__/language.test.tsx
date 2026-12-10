import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import messages from "../../../../messages/en.json";
import zhMessages from "../../../../messages/zh.json";
import { api } from "@/lib/api";
import type { Expression, SpeakingSlots, WeeklyDetail } from "@/lib/language";
import { useSession } from "@/lib/useSession";
import { ExpressionCarousel } from "../ExpressionCarousel";
import { SpeakingPartnerCard } from "../SpeakingPartnerCard";
import { WeeklyReader } from "../WeeklyReader";

vi.mock("@/i18n/navigation", () => ({
  Link: (props: ComponentProps<"a">) => <a {...props} />,
  usePathname: () => "/language",
}));
vi.mock("@/lib/api", () => ({ api: vi.fn() }));
vi.mock("@/lib/useSession", () => ({ useSession: vi.fn(), useRefreshSession: () => vi.fn() }));
const request = vi.mocked(api);
const session = vi.mocked(useSession);

let reduced = false;
beforeEach(() => {
  reduced = false;
  request.mockReset();
  window.matchMedia = vi.fn().mockImplementation(() => ({
    matches: reduced, addEventListener: vi.fn(), removeEventListener: vi.fn(),
  })) as unknown as typeof window.matchMedia;
  Element.prototype.scrollTo = vi.fn();
});
afterEach(cleanup);

const mount = (ui: React.ReactNode, locale: "en" | "zh" = "en") =>
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "zh" ? zhMessages : messages} timeZone="America/Toronto">
      {ui}
    </NextIntlClientProvider>,
  );

const HAN = /\p{Script=Han}/u;

const expr = (id: number, phrase: string, extra: Partial<Expression> = {}): Expression => ({
  id, phrase, category: "idiom", register: "casual", meaning_en: "m", meaning_zh: "义", example_en: "e", example_zh: "例",
  origin_en: "From x.", origin_zh: "来自 x。", origin_source_name: "Wiktionary", origin_source_url: "https://en.wiktionary.org/wiki/x",
  origin_certainty: "attested", ...extra,
});

describe("expression carousel", () => {
  it("has a pause button and marks disputed origins", () => {
    mount(<ExpressionCarousel items={[expr(1, "break the ice"), expr(2, "rule of thumb", { origin_certainty: "disputed" })]} />);
    const pause = screen.getByRole("button", { name: messages.language.expressions.pause });
    fireEvent.click(pause);
    expect(screen.getByRole("button", { name: messages.language.expressions.play })).toBeTruthy();
    expect(screen.getAllByText(messages.language.expressions.maybe.trim())).toHaveLength(1);
    expect(screen.getAllByRole("group", { name: /\/ 2$/ })).toHaveLength(2);
  });

  it("explains expressions in English only on the English site", () => {
    const { container } = mount(<ExpressionCarousel items={[expr(1, "break the ice")]} />);
    expect(HAN.test(container.textContent ?? "")).toBe(false);
  });

  it("adds the Chinese meaning on the Chinese site", () => {
    mount(<ExpressionCarousel items={[expr(1, "break the ice")]} />, "zh");
    expect(screen.getByText("义")).toBeTruthy();
  });

  it("does not offer autoplay controls when reduced motion is requested", () => {
    reduced = true;
    mount(<ExpressionCarousel items={[expr(1, "a"), expr(2, "b")]} />);
    expect(screen.queryByRole("button", { name: messages.language.expressions.pause })).toBeNull();
    expect(screen.getByRole("button", { name: messages.language.expressions.next })).toBeTruthy();
  });
});

const slots = (extra: Partial<SpeakingSlots> = {}): SpeakingSlots => ({ week: "2026-11-16", capacity: 2, remaining: 2, price: 30, mine: null, ...extra });
const user = (balance: number) => ({ user: { points: { balance } }, loading: false }) as unknown as ReturnType<typeof useSession>;

describe("speaking partner card", () => {
  it("asks visitors to log in", async () => {
    session.mockReturnValue({ user: null, loading: false } as unknown as ReturnType<typeof useSession>);
    mount(<SpeakingPartnerCard initial={slots()} />);
    expect((await screen.findByRole("link", { name: messages.language.speaking.login })).getAttribute("href")).toContain("/login?next=");
  });

  it("says when the week is full", async () => {
    session.mockReturnValue(user(100));
    mount(<SpeakingPartnerCard initial={slots({ remaining: 0 })} />);
    expect(await screen.findByText(new RegExp(messages.language.speaking.full))).toBeTruthy();
  });

  it("shows how many points are missing", async () => {
    session.mockReturnValue(user(10));
    mount(<SpeakingPartnerCard initial={slots()} />);
    expect(await screen.findByText(/You need 20 more points/)).toBeTruthy();
  });

  it("applies with an idempotency key and shows the result", async () => {
    session.mockReturnValue(user(100));
    request.mockResolvedValueOnce({}).mockResolvedValueOnce(slots({ remaining: 1, mine: { id: 5, topic: "t", level: "intermediate", availability: "a", status: "requested", partner_name: "", scheduled_for: null, created_at: "" } }));
    mount(<SpeakingPartnerCard initial={slots()} />);
    fireEvent.click(await screen.findByRole("button", { name: messages.language.speaking.apply }));
    fireEvent.change(screen.getByLabelText(messages.language.speaking.form.topic), { target: { value: "Small talk" } });
    fireEvent.change(screen.getByLabelText(messages.language.speaking.form.availability), { target: { value: "Evenings" } });
    fireEvent.click(screen.getByRole("button", { name: /Spend 30 points/ }));
    await waitFor(() => expect(screen.getByText(messages.language.speaking.status.requested)).toBeTruthy());
    const [path, init] = request.mock.calls[0]!;
    expect(path).toBe("/language/speaking/requests");
    expect((init?.headers as Record<string, string>)["Idempotency-Key"]).toBeTruthy();
  });

  it("shows the API's error message when slots ran out meanwhile", async () => {
    session.mockReturnValue(user(100));
    const { ApiError } = await import("@/lib/errors");
    request.mockRejectedValueOnce(new ApiError(409, { code: "slots_full", message: "" })).mockResolvedValueOnce(slots({ remaining: 0 }));
    mount(<SpeakingPartnerCard initial={slots()} />);
    fireEvent.click(await screen.findByRole("button", { name: messages.language.speaking.apply }));
    fireEvent.change(screen.getByLabelText(messages.language.speaking.form.topic), { target: { value: "Small talk" } });
    fireEvent.change(screen.getByLabelText(messages.language.speaking.form.availability), { target: { value: "Evenings" } });
    fireEvent.click(screen.getByRole("button", { name: /Spend 30 points/ }));
    expect(await screen.findByText(messages.errors.codes.slots_full)).toBeTruthy();
  });
});

const detail: WeeklyDetail = {
  week: "2026-11-16", mode: "full_text", title: "Gardens", author: "A", url: "https://example.test/a", source: "Sample",
  meta: {}, summary: { en: "Sum", zh: "摘要" },
  payload: {
    meta: { title: "Gardens", source: "Sample", author: "A", url: "https://example.test/a", published_at: null, license: "CC BY 3.0",
      license_url: "https://creativecommons.org/licenses/by/3.0/", attribution: "This story by A was originally published on Sample.",
      word_count: 20, cefr: "B2", read_minutes: 1, topics: [] },
    summary: { en: "Sum", zh: "摘要" },
    paragraphs: [{ id: "p1", sentences: [
      { id: "p1s1", en: "Volunteers carry soil in buckets.", zh: "志愿者用桶运土。" },
      { id: "p1s2", en: "Neighbours share the harvest.", zh: "邻居分享收成。" },
    ] }],
    long_sentences: [{ sentence_id: "p1s1", chunks: [{ text: "Volunteers carry", role: "subject", zh: "志愿者运" }, { text: "soil in buckets.", role: "object", zh: "桶里的土" }], explanation_zh: "说明" }],
    vocabulary: [{ word: "harvest", lemma: "harvest", pos: "noun", ipa: "", cefr: "B1", meaning_zh: "收成", meaning_en: "crops gathered",
      sentence_id: "p1s2", collocations: [], example: { en: "A good harvest.", zh: "好收成。" } }],
    idioms: [],
    ielts: { writing: [], speaking: [] },
    discussion: [{ en: "Q?", zh: "问？" }],
    quiz: [{ question: "Who carries soil?", options: ["Volunteers", "Cats", "Nobody"], answer_index: 0, explanation_zh: "第一句。" }],
    background: null,
  },
};

describe("weekly reader", () => {
  it("shows no Chinese anywhere on the English site, even with a sentence and its notes open", () => {
    const { container } = mount(<WeeklyReader detail={detail} />);
    const second = screen.getByRole("button", { name: /Neighbours share/ });
    fireEvent.keyDown(second, { key: "Enter" });
    expect(second.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "harvest" })).toBeTruthy();
    expect(screen.queryByRole("radiogroup")).toBeNull();
    for (const tab of screen.getAllByRole("tab")) {
      fireEvent.click(tab);
      expect(HAN.test(container.textContent ?? "")).toBe(false);
    }
  });

  it("switches views and shows a sentence's translation on the Chinese site", () => {
    mount(<WeeklyReader detail={detail} />, "zh");
    const second = screen.getByRole("button", { name: /Neighbours share/ });
    fireEvent.keyDown(second, { key: "Enter" });
    expect(screen.getAllByText("邻居分享收成。").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("radio", { name: zhMessages.language.reader.viewZh }));
    expect(screen.getByText("志愿者用桶运土。")).toBeTruthy();
  });

  it("opens a word card from the text and scores the quiz", () => {
    mount(<WeeklyReader detail={detail} />);
    fireEvent.click(screen.getByText("harvest", { selector: "mark" }));
    expect(screen.getByText("crops gathered")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: messages.language.reader.tabs.quiz }));
    fireEvent.click(within(screen.getByRole("tabpanel")).getByLabelText("Volunteers"));
    expect(screen.getByText(/1 of 1 correct/)).toBeTruthy();
  });

  it("moves between note tabs with the arrow keys", () => {
    mount(<WeeklyReader detail={detail} />);
    const tabs = screen.getAllByRole("tab");
    fireEvent.keyDown(tabs[0]!, { key: "ArrowRight" });
    expect(tabs[1]!.getAttribute("aria-selected")).toBe("true");
  });
});
