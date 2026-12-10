import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MarkEnglish } from "../MarkEnglish";

describe("MarkEnglish", () => {
  it("marks each quoted English run and leaves the Chinese as it is", () => {
    const { container } = render(<p><MarkEnglish text="由更早的英式说法 beat about the bush 演变而来，法语也说 c'est du gâteau。" /></p>);
    const runs = [...container.querySelectorAll('span[lang="en"]')].map((s) => s.textContent);
    expect(runs).toEqual(["beat about the bush", "c'est du gâteau"]);
    expect(container.textContent).toBe("由更早的英式说法 beat about the bush 演变而来，法语也说 c'est du gâteau。");
  });

  it("returns plain Chinese untouched", () => {
    const { container } = render(<p><MarkEnglish text="意思是说话绕圈子。" /></p>);
    expect(container.querySelector("span")).toBeNull();
  });
});
