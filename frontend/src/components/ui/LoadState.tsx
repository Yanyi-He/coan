import type { ReactNode } from "react";

/** A shared vocabulary for unavailable, empty and filtered-empty data. */
export function LoadState({ title, body, children, error = false }: {
  title: string; body?: string; children?: ReactNode; error?: boolean;
}) {
  return (
    <div className={`load-state${error ? " load-state--error" : ""}`} role={error ? "alert" : "status"}>
      <h2 className="t-h4">{title}</h2>
      {body ? <p>{body}</p> : null}
      {children ? <div className="l-cluster">{children}</div> : null}
    </div>
  );
}
