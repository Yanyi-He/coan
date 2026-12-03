import { describe, expect, it } from "vitest";

import { chooseRendition, type FeedPage, fromFeed, type Rendition, validMediaFile } from "../media";

const r = (name: string, w: number, h: number, codec: "h264" | "hevc" = "h264"): Rendition =>
  ({ name, width: w, height: h, bitrate: 1, codec, bytes: 1, url: `https://cdn.test/${name}.mp4` });
const ladder = [r("360p", 360, 640), r("540p", 540, 960), r("720p", 720, 1280), r("720p-hevc", 720, 1280, "hevc")];

describe("chooseRendition", () => {
  it("picks the smallest H.264 rung that covers the player", () => {
    expect(chooseRendition(ladder, 700, false)?.name).toBe("540p");
    expect(chooseRendition(ladder, 300, false)?.name).toBe("360p");
  });
  it("falls back to the largest rung for very tall players", () => {
    expect(chooseRendition(ladder, 4000, false)?.name).toBe("720p");
  });
  it("prefers HEVC at the same size when the device decodes it", () => {
    expect(chooseRendition(ladder, 1200, true)?.codec).toBe("hevc");
  });
  it("handles an empty list", () => {
    expect(chooseRendition([], 600, false)).toBeUndefined();
  });
});

describe("fromFeed", () => {
  it("flattens items and carries the request id for engagement logging", () => {
    const page: FeedPage = {
      request_id: "req-1", experiment: "rank:v1/a", next_cursor: "more",
      items: [{ video: { id: "v1", creator_id: 7 } as never, like_count: 3, comment_count: 1, viewer_liked: true, viewer_following: false, source: "hot", score: 1 }],
    };
    const [v] = fromFeed(page);
    expect(v?.request_id).toBe("req-1");
    expect(v?.creator.id).toBe(7);
    expect(v?.like_count).toBe(3);
  });
});

describe("validMediaFile", () => {
  it("rejects empty, oversized and non-video files", () => {
    expect(validMediaFile({ size: 0, type: "video/mp4" })).toBe("size");
    expect(validMediaFile({ size: 300 * 1024 * 1024, type: "video/mp4" })).toBe("size");
    expect(validMediaFile({ size: 10, type: "image/png" })).toBe("type");
    expect(validMediaFile({ size: 10, type: "video/quicktime" })).toBeNull();
  });
});
