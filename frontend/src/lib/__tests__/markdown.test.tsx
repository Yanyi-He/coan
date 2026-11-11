import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Markdown } from "../markdown";

describe("Markdown", () => {
  it("never renders raw HTML from user content", () => {
    const { container } = render(<Markdown text={'<img src=x onerror="alert(1)"> **hi**'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("strong")?.textContent).toBe("hi");
  });

  it("renders lists and safe links only", () => {
    const { container } = render(<Markdown text={"- one\n- two\n\n[ok](https://canada.ca) [bad](javascript:alert(1))"} />);
    expect(container.querySelectorAll("li")).toHaveLength(2);
    const links = [...container.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    expect(links).toEqual(["https://canada.ca"]);
  });

  it("turns [n] into citations through the callback", () => {
    const { container } = render(<Markdown text="Apply at ServiceOntario [2]." onCite={(n) => <a className="cite">{n}</a>} />);
    expect(container.querySelector(".cite")?.textContent).toBe("2");
  });
});
