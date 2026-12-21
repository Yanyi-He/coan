"use client";

import { useLocale } from "next-intl";
import { useEffect, useRef } from "react";

/**
 * Cloudflare Turnstile for public forms. It adds a hidden `turnstile_token` field to the form it sits
 * in; the backend checks it (apps/core/turnstile.py). Rendered in "interaction-only" mode, so most
 * visitors never see it. Without a site key (development) it renders nothing and the backend skips
 * the check.
 *
 * `resetKey`: pass the form's last result. A token is single-use, so after each submission the
 * widget fetches a fresh one.
 *
 * `onToken`: for callers that send the token themselves instead of submitting the form. Called with
 * each token, and with null when there will be none (no site key, or the script could not load).
 */

type TurnstileApi = {
  render: (el: HTMLElement, options: Record<string, unknown>) => string;
  reset: (id: string) => void;
  remove: (id: string) => void;
};

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

const SCRIPT_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
let siteKeyPromise: Promise<string | null> | null = null;
let scriptPromise: Promise<TurnstileApi> | null = null;

function siteKey(): Promise<string | null> {
  siteKeyPromise ??= fetch("/api/turnstile")
    .then((r) => (r.ok ? r.json() : { siteKey: null }))
    .then((d: { siteKey: string | null }) => d.siteKey)
    .catch(() => null);
  return siteKeyPromise;
}

function loadScript(): Promise<TurnstileApi> {
  scriptPromise ??= new Promise((resolve, reject) => {
    if (window.turnstile) return resolve(window.turnstile);
    const script = document.createElement("script");
    script.src = SCRIPT_SRC;
    script.async = true;
    script.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error("turnstile")));
    script.onerror = () => {
      scriptPromise = null;
      reject(new Error("turnstile"));
    };
    document.head.appendChild(script);
  });
  return scriptPromise;
}

export function Turnstile({
  action,
  resetKey,
  onToken,
}: {
  action: string;
  resetKey?: unknown;
  onToken?: (token: string | null) => void;
}) {
  const locale = useLocale();
  const box = useRef<HTMLDivElement>(null);
  const widget = useRef<string | null>(null);
  const report = useRef(onToken);
  report.current = onToken;

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const key = await siteKey();
      if (!key && !cancelled) report.current?.(null);
      if (!key || cancelled || !box.current) return;
      try {
        const api = await loadScript();
        if (cancelled || !box.current) return;
        widget.current = api.render(box.current, {
          sitekey: key,
          action,
          appearance: "interaction-only",
          size: "flexible",
          theme: "light",
          language: locale === "zh" ? "zh-cn" : "en",
          "response-field-name": "turnstile_token",
          callback: (token: string) => report.current?.(token),
          "error-callback": () => report.current?.(null),
        });
      } catch {
        // The backend will answer challenge_required, and the form shows why
        if (!cancelled) report.current?.(null);
      }
    })();
    return () => {
      cancelled = true;
      if (widget.current) window.turnstile?.remove(widget.current);
      widget.current = null;
    };
  }, [action, locale]);

  useEffect(() => {
    if (resetKey !== undefined && widget.current) window.turnstile?.reset(widget.current);
  }, [resetKey]);

  return <div ref={box} className="turnstile" />;
}
