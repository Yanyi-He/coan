"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { usePathname } from "@/i18n/navigation";
import { OPEN_CHAT_EVENT } from "@/lib/constants";

/**
 * The Chat now button in the bottom-right corner. It stays a few KB: the panel is loaded on first
 * open (or when the pointer reaches the button), and stays mounted afterwards so the conversation
 * survives closing and reopening.
 */

const loadPanel = () => import("./ChatPanel").then((m) => m.ChatPanel);
const ChatPanel = dynamic(loadPanel, { ssr: false });

/** Pages with their own chat or a form that needs the whole screen. */
const HIDDEN_ON = ["/assistant/settlement", "/assistant/language", "/language/words", "/login", "/register", "/forgot-password", "/reset-password", "/verify-email"];
const NUDGE_KEY = "coan:concierge-nudge";
const NUDGE_DELAY_MS = 6000;

const AVATAR_SRC = "/images/coan/assistant/avatar-96.webp";

export function ChatLauncher() {
  const t = useTranslations("concierge");
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [nudge, setNudge] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const hidden = HIDDEN_ON.some((p) => pathname === p || pathname.startsWith(`${p}/`));

  // One nudge per browser session, a few seconds after the first page that shows the button.
  useEffect(() => {
    if (hidden || open) return;
    let seen = true;
    try {
      seen = sessionStorage.getItem(NUDGE_KEY) === "1";
    } catch {
      /* storage disabled: no nudge */
    }
    if (seen) return;
    const timer = window.setTimeout(() => {
      setNudge(true);
      try {
        sessionStorage.setItem(NUDGE_KEY, "1");
      } catch {
        /* ignore */
      }
    }, NUDGE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [hidden, open]);

  const show = useCallback(() => {
    setNudge(false);
    setLoaded(true);
    setOpen(true);
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    buttonRef.current?.focus();
  }, []);

  // Buttons elsewhere on a page can open the panel (components/assistant/OpenChatButton.tsx)
  useEffect(() => {
    if (hidden) return;
    window.addEventListener(OPEN_CHAT_EVENT, show);
    return () => window.removeEventListener(OPEN_CHAT_EVENT, show);
  }, [hidden, show]);

  // Moving to a page that hides the button closes the panel too
  useEffect(() => {
    if (hidden) setOpen(false);
  }, [hidden]);

  if (hidden) return null;

  return (
    <div className="concierge" data-open={open || undefined}>
      {nudge && !open ? (
        <div className="concierge-nudge" role="status">
          <button type="button" className="concierge-nudge__body" onClick={show}>
            {t("nudge")}
          </button>
          <button type="button" className="concierge-nudge__close" aria-label={t("dismiss")} onClick={() => setNudge(false)}>
            <Icon name="close" size={16} />
          </button>
        </div>
      ) : null}

      {loaded ? <ChatPanel id="concierge-panel" open={open} onClose={close} /> : null}

      <button
        ref={buttonRef}
        type="button"
        className="concierge-fab"
        aria-expanded={open}
        aria-controls={loaded ? "concierge-panel" : undefined}
        onClick={() => (open ? close() : show())}
        onPointerEnter={() => void loadPanel()}
        onFocus={() => void loadPanel()}
      >
        <span className="concierge-avatar concierge-avatar--fab">
          <Image src={AVATAR_SRC} alt="" width={36} height={36} />
        </span>
        <span className="concierge-fab__label">{t("launcher")}</span>
      </button>
    </div>
  );
}
