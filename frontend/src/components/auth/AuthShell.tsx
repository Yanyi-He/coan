import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { LogoMark } from "@/components/brand/Logo";

export async function AuthShell({ children }: { children: ReactNode }) {
  const t = await getTranslations("auth.aside");
  return (
    <div className="auth">
      <aside className="auth__aside">
        <div>
          <LogoMark className="brand__mark" />
          <h2 className="t-h2" style={{ marginTop: 32, maxWidth: "16ch" }}>
            {t("title")}
          </h2>
          <ul>
            <li><b>100</b><span>{t("signup")}</span></li>
            <li><b>+20</b><span>{t("events")}</span></li>
            <li><b>+50</b><span>{t("mentor")}</span></li>
          </ul>
        </div>
        <p className="t-small" style={{ color: "var(--text-on-dark-muted)" }}>{t("privacy")}</p>
      </aside>
      <div className="auth__main">
        <div className="auth__form">{children}</div>
      </div>
    </div>
  );
}
