import type { ReactNode } from "react";

export function PageHead({
  title,
  lead,
  actions,
  crumbs,
}: {
  title: string;
  lead?: string;
  actions?: ReactNode;
  crumbs?: ReactNode;
}) {
  return (
    <header className="page-head">
      <div className="l-container">
        {crumbs ? <nav className="breadcrumb" aria-label="Breadcrumb">{crumbs}</nav> : null}
        <div className="page-head__row">
          <div>
            <h1 className="t-h1">{title}</h1>
            {lead ? <p className="t-lead">{lead}</p> : null}
          </div>
          {actions ? <div className="l-cluster">{actions}</div> : null}
        </div>
      </div>
    </header>
  );
}
