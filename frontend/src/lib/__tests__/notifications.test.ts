import { describe, expect, it } from "vitest";
import { notificationPagePath } from "../notifications";

describe("notification cursor URLs", () => {
  it("routes a backend URL through the BFF without losing the cursor", () => {
    expect(notificationPagePath("http://backend:8000/api/v1/notifications?cursor=cD0zMA%3D%3D&page_size=30"))
      .toBe("/notifications?cursor=cD0zMA%3D%3D&page_size=30");
  });
  it("accepts a relative notification URL and stops at the last page", () => {
    expect(notificationPagePath("/api/v1/notifications?cursor=abc")).toBe("/notifications?cursor=abc");
    expect(notificationPagePath(null)).toBeUndefined();
  });
  it("does not follow an unexpected upstream resource", () => {
    expect(() => notificationPagePath("https://example.org/api/v1/accounts")).toThrow();
  });
});
