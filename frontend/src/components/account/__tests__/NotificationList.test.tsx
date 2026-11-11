import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import messages from "../../../../messages/en.json";
import { api } from "@/lib/api";
import { NotificationList } from "../NotificationList";

vi.mock("@/lib/api", () => ({ api: vi.fn() }));
vi.mock("@/i18n/navigation", () => ({ Link: (props: ComponentProps<"a">) => <a {...props} /> }));
const request = vi.mocked(api);
const notice = (id: number, title: string) => ({ id, actor: null, verb: "event_confirmed", target_type: "event", target_id: "event", data: { title: { en: title, zh: title } }, read_at: null, created_at: "2026-10-18T14:00:00Z" });
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<NextIntlClientProvider locale="en" messages={messages}><QueryClientProvider client={client}><NotificationList /></QueryClientProvider></NextIntlClientProvider>);
}
beforeEach(() => request.mockReset());
afterEach(cleanup);

describe("notification reading and recovery", () => {
  it("shows failure instead of an empty inbox and can retry", async () => {
    request.mockRejectedValueOnce(new Error("offline"));
    mount();
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText(messages.notifications.empty)).toBeNull();
    request.mockResolvedValueOnce({ results: [], next: null, previous: null });
    fireEvent.click(screen.getByRole("button", { name: messages.common.retry }));
    expect(await screen.findByText(messages.notifications.empty)).toBeTruthy();
  });
  it("keeps already-loaded notifications when a later page fails, then retries that cursor", async () => {
    request.mockResolvedValueOnce({ results: [notice(1, "First event")], next: "http://backend:8000/api/v1/notifications?cursor=next-page", previous: null });
    mount();
    const more = await screen.findByRole("button", { name: messages.notifications.loadMore });
    request.mockRejectedValueOnce(new Error("offline"));
    fireEvent.click(more);
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText(/First event/)).toBeTruthy();
    request.mockResolvedValueOnce({ results: [notice(1, "First event"), notice(2, "Second event")], next: null, previous: null });
    fireEvent.click(screen.getByRole("button", { name: messages.common.retry }));
    expect(await screen.findByText(/Second event/)).toBeTruthy();
    expect(screen.getAllByText(/First event/)).toHaveLength(1);
    expect(request.mock.calls[1]?.[0]).toBe("/notifications?cursor=next-page");
    await waitFor(() => expect(screen.queryByRole("button", { name: messages.notifications.loadMore })).toBeNull());
  });
});
