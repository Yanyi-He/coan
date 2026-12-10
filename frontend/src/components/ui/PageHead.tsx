import type { ReactNode } from "react";
import { LogoEngraving } from "@/components/brand/Logo";
import { Breadcrumb } from "@/components/ui/Breadcrumb";

const CJK = /[\u3400-\u9fff\uf900-\ufaff]/;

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
    <header className="page-head" data-tone="dark">
      <LogoEngraving className="page-head__watermark" />
      <div className="l-container">
        {crumbs ? <Breadcrumb>{crumbs}</Breadcrumb> : null}
        <div className="page-head__row">
          <div>
            {/* Latin-only titles (job titles, article titles) keep the Latin face on Chinese pages */}
            <h1 className="t-h1" lang={CJK.test(title) ? undefined : "en"}>{title}</h1>
            {lead ? <p className="t-lead">{lead}</p> : null}
          </div>
          {actions ? <div className="l-cluster">{actions}</div> : null}
        </div>
      </div>
    </header>
  );
}
