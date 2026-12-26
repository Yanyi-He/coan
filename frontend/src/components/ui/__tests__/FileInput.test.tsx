import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";

import messages from "../../../../messages/zh.json";
import { FileInput } from "../FileInput";

afterEach(cleanup);

it("names the chosen files, and forgets them when the form is reset", () => {
  const changed = vi.fn();
  render(
    <NextIntlClientProvider locale="zh" messages={messages}>
      <form aria-label="f"><FileInput aria-label="photos" multiple onChange={changed} /></form>
    </NextIntlClientProvider>,
  );
  expect(screen.getByText("还没有选择文件")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("photos"), { target: { files: [new File(["x"], "a.jpg"), new File(["x"], "b.jpg")] } });
  expect(changed).toHaveBeenCalledOnce();
  expect(screen.getByText("a.jpg, b.jpg")).toBeTruthy();
  fireEvent.reset(screen.getByRole("form"));
  expect(screen.getByText("还没有选择文件")).toBeTruthy();
});
