import { type RouteKey, matchRoutes, routeByKey } from "@/content/concierge";

import { api } from "./api";

/**
 * Asks the Chat now model, and falls back to keyword matching in the browser whenever it cannot
 * answer: no key configured, today's allowance used up, too many questions this hour, the bot check
 * not passed, or no reply in time. The visitor always gets somewhere to go.
 */

export const MAX_QUESTION_CHARS = 500;
const MAX_PREVIOUS = 3;
const TIMEOUT_MS = 15_000;
const PASS_KEY = "coan:concierge-pass";

export type Answer = {
  /** The model's own words; null when keywords decided. */
  text: string | null;
  /** Which stock sentence to show when there is no text. */
  kind: "matched" | "settlement" | "none" | "limit";
  routes: RouteKey[];
  handoff: boolean;
};

type Reply =
  | { mode: "model"; reply: string; routes: string[]; handoff_settlement: boolean; pass?: string }
  | { mode: "keywords"; reason: "daily_limit" | "unavailable" | "off"; pass?: string };

const storedPass = () => {
  try {
    return sessionStorage.getItem(PASS_KEY) ?? undefined;
  } catch {
    return undefined;
  }
};

const keepPass = (value: string | null) => {
  try {
    if (value) sessionStorage.setItem(PASS_KEY, value);
    else sessionStorage.removeItem(PASS_KEY);
  } catch {
    /* storage disabled: the check runs again next time */
  }
};

export const hasPass = () => storedPass() !== undefined;

export function keywordAnswer(question: string, limited = false): Answer {
  const routes = matchRoutes(question);
  if (routes[0] === "settlement") return { text: null, kind: "settlement", routes: routes.slice(1), handoff: true };
  if (routes.length) return { text: null, kind: limited ? "limit" : "matched", routes, handoff: false };
  return { text: null, kind: "none", routes: ["contact"], handoff: true };
}

const isRoute = (key: string): key is RouteKey => routeByKey(key as RouteKey) !== undefined;

export async function askConcierge(
  question: string,
  previous: string[],
  token: string | null,
  signal?: AbortSignal,
): Promise<Answer> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  try {
    const reply = await api<Reply>("/agent/concierge", {
      method: "POST",
      json: {
        question,
        previous: previous.slice(-MAX_PREVIOUS),
        ...(token ? { turnstile_token: token } : {}),
        ...(storedPass() ? { pass: storedPass() } : {}),
      },
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
    if (reply.pass) keepPass(reply.pass);
    if (reply.mode === "model") {
      return { text: reply.reply, kind: "matched", routes: reply.routes.filter(isRoute), handoff: reply.handoff_settlement };
    }
    return keywordAnswer(question, reply.reason === "daily_limit");
  } catch (error) {
    if (signal?.aborted) throw error;
    const code = (error as { code?: string }).code ?? "";
    if (code.startsWith("challenge_")) keepPass(null); // expired, or from another network
    return keywordAnswer(question, (error as { status?: number }).status === 429);
  }
}
