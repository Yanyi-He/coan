"use client";

import { ApiError, type ErrorBody } from "./errors";

/** Browser-side call through the BFF proxy. Never talks to Django directly. */
export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(`/api/bff${path}`, {
    ...rest,
    headers: {
      ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
      "Accept-Language": document.documentElement.lang.startsWith("zh") ? "zh" : "en",
      ...headers,
    },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, (data as { error?: ErrorBody }).error);
  return data as T;
}

/** Save a file served by the API. The response is read first, so an error is shown on the page, not saved. */
export async function download(path: string, fallbackName: string): Promise<void> {
  const res = await fetch(`/api/bff${path}`);
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { error?: ErrorBody };
    throw new ApiError(res.status, data.error);
  }
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Parse a text/event-stream response into {event, data} frames. */
export async function* readEventStream(
  response: Response,
): AsyncGenerator<{ event: string; data: Record<string, unknown> }> {
  if (!response.body) return;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const frame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      let event = "message";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) yield { event, data: JSON.parse(data) as Record<string, unknown> };
      boundary = buffer.indexOf("\n\n");
    }
  }
}
