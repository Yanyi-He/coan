// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { DEVICE_COOKIE } from "@/lib/device";
import middleware from "@/middleware";

function visit(path: string, cookie?: string) {
  const headers = new Headers({ "accept-language": "zh" });
  if (cookie) headers.set("cookie", cookie);
  return middleware(new NextRequest(`http://localhost:3000${path}`, { headers }));
}

describe("device id for the video feed", () => {
  it("issues a site-wide device id on the first visit to the feed", () => {
    const res = visit("/zh/media");
    const set = res.cookies.get(DEVICE_COOKIE);
    expect(set?.value).toMatch(/^[0-9a-f-]{36}$/);
    expect(set?.path).toBe("/");
    expect(set?.httpOnly).toBe(true);
    // Next forwards this header's cookies to the same request, so the server-rendered first
    // page already sees the id.
    expect(res.headers.get("x-middleware-set-cookie")).toContain(`${DEVICE_COOKIE}=${set?.value}`);
  });

  it("keeps an existing device id", () => {
    const res = visit("/en/media", `${DEVICE_COOKIE}=0b9c2a8e-6f1d-4c3b-9a7e-5d4c3b2a1f00`);
    expect(res.cookies.get(DEVICE_COOKIE)).toBeUndefined();
  });

  it("replaces a malformed device id", () => {
    const res = visit("/zh/media", `${DEVICE_COOKIE}=not-a-uuid`);
    expect(res.cookies.get(DEVICE_COOKIE)?.value).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("does not set the cookie on other pages", () => {
    for (const path of ["/zh", "/zh/forum", "/en/media/studio"]) {
      expect(visit(path).cookies.get(DEVICE_COOKIE)).toBeUndefined();
    }
  });
});
