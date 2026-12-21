"use client";

import type { ReactNode } from "react";

import { OPEN_CHAT_EVENT } from "@/lib/constants";

/** Opens the Chat now panel, which lives in the layout (components/concierge/ChatLauncher.tsx). */
export function OpenChatButton({ children }: { children: ReactNode }) {
  return (
    <button type="button" className="c-btn c-btn--action" onClick={() => window.dispatchEvent(new Event(OPEN_CHAT_EVENT))}>
      {children}
    </button>
  );
}
