import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";

export default async function NotFound() {
  const t = await getTranslations("errors.notFound");
  return (
    <div className="l-container l-section">
      <h1 className="t-h1">{t("title")}</h1>
      <p className="t-lead" style={{ margin: "12px 0 28px" }}>{t("body")}</p>
      <div className="l-cluster">
        <Link className="c-btn" href="/">{t("home")}</Link>
        <Link className="c-btn c-btn--secondary" href="/assistant/settlement">{t("ask")}</Link>
      </div>
    </div>
  );
}
