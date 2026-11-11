"use client";

import { useTranslations } from "next-intl";

export interface Trace {
  arm: string | null;
  probs: Record<string, number>;
  intents: string[];
  sources: { n: number; title: string; doc: string }[];
  tools: { name: string; results: number }[];
  subquestions: string[];
  critic?: { groundedness?: number; citation_coverage?: number; score?: number };
  revised?: boolean;
  latencyMs?: number;
  policyVersion?: number;
}

/**
 * "How this answer was made": exposes the bandit's strategy choice and the
 * agent's steps, so members can see why an answer looks the way it does.
 */
export function TurnTrace({ trace, streaming }: { trace: Trace; streaming: boolean }) {
  const t = useTranslations("assistant.trace");
  if (!trace.arm) return streaming ? <p className="trace">{t("planning")}</p> : null;
  const probs = Object.entries(trace.probs).sort((a, b) => b[1] - a[1]);

  return (
    <details className="trace">
      <summary>
        {t("summary", { strategy: t(`arms.${trace.arm}`) })}
        {trace.revised ? ` · ${t("revised")}` : ""}
      </summary>
      <ol>
        <li>
          {t("chose", { strategy: t(`arms.${trace.arm}`), p: Math.round((trace.probs[trace.arm] ?? 0) * 100) })}
          {probs.length ? (
            <ul style={{ listStyle: "none", padding: 0, marginTop: 6 }}>
              {probs.map(([arm, p]) => (
                <li key={arm}>
                  <span className="prob" style={{ width: `${Math.max(2, p * 120)}px` }} />
                  {t(`arms.${arm}`)} {Math.round(p * 100)}%
                </li>
              ))}
            </ul>
          ) : null}
        </li>
        {trace.intents.length ? <li>{t("topics", { topics: trace.intents.map((i) => t(`intents.${i}`)).join(", ") })}</li> : null}
        {trace.subquestions.length ? <li>{t("split", { n: trace.subquestions.length })}: {trace.subquestions.join(" / ")}</li> : null}
        {trace.sources.length ? <li>{t("retrieved", { n: trace.sources.length })}</li> : null}
        {trace.tools.map((tool) => (
          <li key={tool.name}>{t("tool", { name: t(`tools.${tool.name}`), n: tool.results })}</li>
        ))}
        {trace.critic?.score !== undefined ? (
          <li>{t("critic", { score: Math.round((trace.critic.groundedness ?? 0) * 100) })}{trace.revised ? ` ${t("revisedNote")}` : ""}</li>
        ) : null}
        {trace.latencyMs ? <li>{t("latency", { s: (trace.latencyMs / 1000).toFixed(1), v: trace.policyVersion ?? 0 })}</li> : null}
      </ol>
    </details>
  );
}
