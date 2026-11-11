"use client";

import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";

import { Icon } from "@/components/ui/Icon";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";

interface VoteResult {
  score: number;
  my_vote: -1 | 0 | 1;
}

/** Optimistic up/down vote; rolls back if the API rejects it. */
export function VoteControl({
  target,
  id,
  score,
  myVote,
  row,
}: {
  target: "posts" | "comments";
  id: number;
  score: number;
  myVote: -1 | 0 | 1;
  row?: boolean;
}) {
  const t = useTranslations("forum.vote");
  const router = useRouter();
  const [state, setState] = useState({ score, myVote });
  const [, startTransition] = useTransition();
  const [hint, setHint] = useState<string | null>(null);

  function cast(value: -1 | 1) {
    const next = state.myVote === value ? 0 : value;
    const previous = state;
    setState({ score: state.score - state.myVote + next, myVote: next });
    setHint(null);
    startTransition(async () => {
      try {
        const res = await api<VoteResult>(`/forum/${target}/${id}/vote`, { method: "POST", json: { value: next } });
        setState({ score: res.score, myVote: res.my_vote });
      } catch (err) {
        setState(previous);
        if (err instanceof ApiError && err.status === 401) router.push("/login");
        else if (err instanceof ApiError && err.code === "self_vote") setHint(t("self"));
      }
    });
  }

  return (
    <div className={row ? "c-vote c-vote--row" : "c-vote"}>
      <button type="button" className="up" aria-pressed={state.myVote === 1} aria-label={t("up")} onClick={() => cast(1)}>
        <Icon name="arrowUp" size={18} />
      </button>
      <span className="c-vote__score" aria-live="polite">
        {state.score}
      </span>
      <button type="button" className="down" aria-pressed={state.myVote === -1} aria-label={t("down")} onClick={() => cast(-1)}>
        <Icon name="arrowDown" size={18} />
      </button>
      {hint ? (
        <span className="u-visually-hidden" role="status">
          {hint}
        </span>
      ) : null}
    </div>
  );
}
