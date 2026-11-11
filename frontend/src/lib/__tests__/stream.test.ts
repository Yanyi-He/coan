import { describe, expect, it } from "vitest";

import { readEventStream } from "../api";

function streamOf(chunks: string[]): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      const enc = new TextEncoder();
      for (const c of chunks) controller.enqueue(enc.encode(c));
      controller.close();
    },
  });
  return new Response(body, { headers: { "content-type": "text/event-stream" } });
}

describe("readEventStream", () => {
  it("reassembles frames split across network chunks", async () => {
    const res = streamOf(['event: plan\ndata: {"arm":"rag"}\n\nevent: tok', 'en\ndata: {"text":"Hi"}\n\n']);
    const frames = [];
    for await (const f of readEventStream(res)) frames.push(f);
    expect(frames).toEqual([
      { event: "plan", data: { arm: "rag" } },
      { event: "token", data: { text: "Hi" } },
    ]);
  });
});
