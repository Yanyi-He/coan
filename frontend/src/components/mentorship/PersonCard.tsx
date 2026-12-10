import { useTranslations } from "next-intl";
import { Fragment, type ReactNode } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Link } from "@/i18n/navigation";
import type { PublicProfile } from "@/lib/types";

import { RequestMentorButton } from "./RequestMentorButton";

/**
 * "A · B · C" where each item stays on one line and a line may only break after a dot,
 * so no line starts with one and "在加拿大 15 年" never splits.
 */
function Dotted({ items }: { items: ReactNode[] }) {
  return items.filter(Boolean).map((x, i) => (
    <Fragment key={i}>
      {i > 0 ? <><span className="nw">{"\u00a0·"}</span> </> : null}
      <span className="nw">{x}</span>
    </Fragment>
  ));
}

/**
 * One member in the public mentorship directory. Shows only the fields a member agreed to
 * publish; there is no contact information to show. Used on the server (directory pages) and
 * on the client (the live preview on the application form), so it stays synchronous.
 */
export function PersonCard({
  person,
  canRequest = false,
  preview = false,
  fit,
}: {
  person: PublicProfile;
  /** Signed-in visitors can send a request to an open mentor. */
  canRequest?: boolean;
  /** The applicant's own card on the form: no actions, labelled as a preview. */
  preview?: boolean;
  /** Recommendation score (0–1) and its parts, for signed-in mentees. */
  fit?: { score: number; breakdown?: Record<string, number> };
}) {
  const t = useTranslations("mentorship");
  const tp = useTranslations("mentorship.people");
  const tf = useTranslations("forum");
  const name = person.user.display_name || person.user.username;
  const isMentor = person.role === "mentor";
  const spots = person.spots_left ?? 0;
  const open = isMentor ? person.is_open && spots > 0 : true;
  const place = [person.city, person.province].filter(Boolean).join(", ");
  const headingId = `person-${person.id}`;
  const canAct = !preview && !person.demo && isMentor && open;

  return (
    <article
      className={`person-card person-card--${person.role} glass glass--light${preview ? "" : " glass--lift"}`}
      aria-labelledby={headingId}
    >
      <header className="person-card__head">
        <Avatar name={name || "?"} src={person.user.avatar} size="lg" />
        <div className="person-card__who">
          <h3 id={headingId} className="person-card__name">{name || tp("noName")}</h3>
          <p className="person-card__meta">
            <Dotted
              items={[
                <span key="role" className="person-card__role">{isMentor ? tp("roleMentor") : tp("roleMentee")}</span>,
                place,
                t("yearsInCanada", { n: person.years_in_canada }),
              ]}
            />
          </p>
        </div>
        {person.demo ? <span className="person-card__flag">{tp("sample")}</span> : null}
        {preview ? <span className="person-card__flag">{tp("preview")}</span> : null}
        {fit ? <span className="person-card__flag person-card__flag--fit">{t("matchScore", { n: Math.round(fit.score * 100) })}</span> : null}
      </header>

      {person.headline ? <p className="person-card__headline">{person.headline}</p> : null}
      {person.occupation ? (
        <p className="person-card__job">
          {person.occupation}
          {person.industry ? <> · {t(`industries.${person.industry}`)}</> : null}
        </p>
      ) : null}
      {person.bio ? <p className="person-card__bio">{person.bio}</p> : null}
      {person.machine_translated ? <p className="machine-note">{tf("machineTranslated")}</p> : null}

      {person.topics.length ? (
        <div className="person-card__topics">
          <p className="person-card__label">{isMentor ? tp("offers") : tp("needs")}</p>
          <ul className="person-card__chips">
            {person.topics.map((x) => (
              <li key={x}>{t(`topics.${x}`)}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {fit?.breakdown ? (
        <dl className="person-card__fit" aria-label={t("matchBreakdown")}>
          {Object.entries(fit.breakdown).map(([k, v]) => (
            <div key={k}>
              <dt>{t(`breakdown.${k}`)}</dt>
              <dd><i style={{ width: `${Math.round(v * 100)}%` }} /></dd>
            </div>
          ))}
        </dl>
      ) : null}

      <footer className="person-card__foot">
        <p className="person-card__status">
          <Dotted
            items={[
              person.languages.map((l) => t(`languages.${l}`)).join(" / "),
              <span key="status" className={open ? "is-open" : "is-full"}>
                {isMentor ? (open ? t("spotsLeft", { n: spots }) : t("full")) : tp("lookingForMentor")}
              </span>,
            ]}
          />
        </p>
        {canAct && canRequest ? <RequestMentorButton mentorId={Number(person.id)} /> : null}
        {canAct && !canRequest ? (
          <Link className="person-card__cta" href="/mentorship/apply?role=mentee">{tp("requestCta")}</Link>
        ) : null}
      </footer>
    </article>
  );
}
