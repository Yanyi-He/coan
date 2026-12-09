import { getTranslations } from "next-intl/server";

import { PageHead } from "@/components/ui/PageHead";
import { Link } from "@/i18n/navigation";

export default async function NotFound() {
  const t = await getTranslations("errors.notFound");
  return (
    <>
      <PageHead title={t("title")} />
      <section className="l-container l-section">
        <p className="t-lead" style={{ margin: "0 0 28px", maxWidth: "60ch" }}>{t("body")}</p>
        <div className="l-cluster">
          <Link className="c-btn c-btn--primary" href="/">{t("home")}</Link>
          <Link className="c-btn c-btn--secondary" href="/assistant/settlement">{t("ask")}</Link>
        </div>
      </section>
    </>
  );
}
