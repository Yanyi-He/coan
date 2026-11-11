import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import messages from "../../../../messages/en.json";
import { CanadaCommunityMap } from "../CanadaCommunityMap";

vi.mock("@/i18n/navigation", () => ({ Link: (props: ComponentProps<"a">) => <a {...props} /> }));
afterEach(cleanup);
const mount = () => render(<NextIntlClientProvider locale="en" messages={messages}><CanadaCommunityMap /></NextIntlClientProvider>);

describe("Canada demographic map", () => {
  it("includes all provinces and territories with accessible population labels", () => {
    mount();
    expect(screen.getAllByRole("button", { name: /: [\d,]+ people$/ })).toHaveLength(13);
    expect(screen.getByText(/not citizenship, newcomer or COAN membership/)).toBeTruthy();
  });
  it("selects the same province from a circle or keyboard", () => {
    mount();
    fireEvent.keyDown(screen.getByRole("button", { name: "Alberta: 164,230 people" }), { key: "Enter" });
    expect(within(screen.getByRole("complementary")).getByRole("heading", { name: "Alberta" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Alberta: 164,230 people" }).getAttribute("aria-pressed")).toBe("true");
  });
  it("searches region names and clearly reports no matches", () => {
    mount();
    fireEvent.change(screen.getByLabelText("Search the map"), { target: { value: "Nunavut" } });
    expect(screen.getAllByRole("button", { name: /: [\d,]+ people$/ })).toHaveLength(1);
    fireEvent.change(screen.getByLabelText("Explore a region"), { target: { value: "NU" } });
    expect(within(screen.getByRole("complementary")).getByText(/0.004%/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Search the map"), { target: { value: "nowhere" } });
    expect(screen.getByRole("status").textContent).toContain("No matching region");
  });
});
