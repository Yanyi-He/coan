"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import type { Match, MatchRequest } from "@/lib/types";
import { useRefreshSession } from "@/lib/useSession";

export function MatchesBoard() {
  const t = useTranslations("mentorship.board");
  const tm = useTranslations("mentorship");
  const te = useTranslations("errors");
  const locale = useLocale();
  const refreshSession = useRefreshSession();
  const requests = useQuery({ queryKey: ["m-requests"], queryFn: () => api<{ incoming: MatchRequest[]; outgoing: MatchRequest[] }>("/mentorship/requests") });
  const matches = useQuery({ queryKey: ["m-matches"], queryFn: () => api<{ results: Match[] }>("/mentorship/matches") });

  async function act(path: string, body?: unknown) {
    try {
      await api(path, { method: "POST", json: body ?? {} });
    } catch (err) {
      window.alert(err instanceof ApiError && te.has(`codes.${err.code}`) ? te(`codes.${err.code}`) : te("generic"));
    }
    await Promise.all([requests.refetch(), matches.refetch()]);
    refreshSession();
  }

  const incoming = (requests.data?.incoming ?? []).filter((r) => r.status === "pending");
  const outgoing = requests.data?.outgoing ?? [];
  const list = matches.data?.results ?? [];

  return (
    <div className="l-stack" style={{ ["--stack" as string]: "48px" }}>
      <section aria-labelledby="matches-h">
        <h2 id="matches-h" className="t-h3" style={{ marginBottom: 16 }}>{t("matches")}</h2>
        {list.length === 0 ? (
          <div className="c-empty">
            <p>{t("noMatches")}</p>
            <Link className="c-btn" href="/mentorship/people?role=mentor">{t("browse")}</Link>
          </div>
        ) : (
          <div className="mentor-grid">
            {list.map((m) => (
              <article key={m.id} className="c-card mentor-card">
                <div className="mentor-card__head">
                  <Avatar name={m.partner.user.display_name || m.partner.user.username} src={m.partner.user.avatar} size="lg" />
                  <div>
                    <p className="t-meta">{m.my_role === "mentor" ? t("yourMentee") : t("yourMentor")}</p>
                    <h3 className="mentor-card__headline">{m.partner.user.display_name || m.partner.user.username}</h3>
                    <p className="t-meta">{m.partner.headline}</p>
                  </div>
                </div>
                {m.status === "active" && m.partner.contact_value ? (
                  <p className="c-notice c-notice--success">
                    {tm(`contactMethods.${m.partner.contact_method}`)}: <strong>{m.partner.contact_value}</strong>
                  </p>
                ) : (
                  <span className="c-badge">{t(`status.${m.status}`)}</span>
                )}
                <p className="t-meta">{t("since", { date: formatDate(m.started_at, locale) })}</p>
                {m.status === "active" ? (
                  <div className="mentor-card__foot">
                    <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={() => act(`/mentorship/matches/${m.id}/complete`)}>
                      {(m.my_role === "mentor" ? m.mentor_confirmed : m.mentee_confirmed) ? t("waitingPartner") : t("complete")}
                    </button>
                    <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => window.confirm(t("endConfirm")) && act(`/mentorship/matches/${m.id}/end`)}>
                      {t("end")}
                    </button>
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </section>

      {incoming.length ? (
        <section aria-labelledby="incoming-h">
          <h2 id="incoming-h" className="t-h3" style={{ marginBottom: 16 }}>{t("incoming")}</h2>
          <div className="mentor-grid">
            {incoming.map((r) => (
              <article key={r.id} className="c-card mentor-card">
                <div className="mentor-card__head">
                  <Avatar name={r.mentee.user.display_name || r.mentee.user.username} src={r.mentee.user.avatar} />
                  <div>
                    <h3 className="t-h4">{r.mentee.user.display_name || r.mentee.user.username}</h3>
                    <p className="t-meta">{r.mentee.headline}</p>
                  </div>
                </div>
                <div className="l-cluster" style={{ ["--cluster" as string]: "6px" }}>
                  {r.mentee.needs.map((n) => <span key={n} className="c-tag">{tm(`topics.${n}`)}</span>)}
                </div>
                <blockquote className="prose" style={{ margin: 0 }}>{r.message}</blockquote>
                <div className="mentor-card__foot">
                  <button type="button" className="c-btn c-btn--primary c-btn--sm" onClick={() => act(`/mentorship/requests/${r.id}/accept`)}>{t("accept")}</button>
                  <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={() => act(`/mentorship/requests/${r.id}/decline`)}>{t("decline")}</button>
                </div>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {outgoing.length ? (
        <section aria-labelledby="outgoing-h">
          <h2 id="outgoing-h" className="t-h3" style={{ marginBottom: 16 }}>{t("outgoing")}</h2>
          <ul className="ledger">
            {outgoing.map((r) => (
              <li key={r.id}>
                <span>{r.mentor.user.display_name || r.mentor.user.username} <span className="t-meta">{r.mentor.headline}</span></span>
                <span className="l-cluster">
                  <span className="c-badge">{t(`requestStatus.${r.status}`)}</span>
                  {r.status === "pending" ? (
                    <button type="button" className="c-btn c-btn--quiet c-btn--sm" onClick={() => act(`/mentorship/requests/${r.id}/withdraw`)}>{t("withdraw")}</button>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
