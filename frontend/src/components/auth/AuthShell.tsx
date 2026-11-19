import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { LogoMark } from "@/components/brand/Logo";
import { Photo, photoCredit } from "@/components/ui/Photo";

export async function AuthShell({ children }: { children: ReactNode }) {
  const [t, th, locale] = await Promise.all([getTranslations("auth.aside"), getTranslations("home.hero"), getLocale()]);
  const credit = photoCredit("herbert-lake-dawn", locale, th("photoBy"));
  return (
    <div className="auth">
      <aside className="auth__aside">
        <Photo id="herbert-lake-dawn" sizes="(max-width: 900px) 100vw, 45vw" className="auth__photo" priority />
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
        <div className="auth__foot">
          <p className="t-small">{t("privacy")}</p>
          <p className="auth__credit">{credit.caption} · {credit.credit}</p>
        </div>
      </aside>
      <div className="auth__main">
        <div className="auth__form">{children}</div>
      </div>
    </div>
  );
}
