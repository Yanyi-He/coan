import { describe, expect, it } from "vitest";

import { dateParts, initials, relativeTime } from "../format";

describe("format", () => {
  it("builds calendar parts in Toronto time", () => {
    // 2026-11-16T03:00Z is still Nov 15 in Toronto.
    expect(dateParts("2026-11-16T03:00:00Z", "en").day).toBe("15");
  });

  it("uses the last two characters for Chinese names", () => {
    expect(initials("陈雨")).toBe("陈雨");
    expect(initials("欧阳娜娜")).toBe("娜娜");
    expect(initials("Lin Wei")).toBe("LW");
  });

  it("describes relative times in the reader's language", () => {
    const now = Date.parse("2026-11-10T12:00:00Z");
    expect(relativeTime("2026-11-10T10:00:00Z", "en", now)).toBe("2 hours ago");
    expect(relativeTime("2026-11-10T10:00:00Z", "zh", now)).toBe("2小时前");
  });
});
