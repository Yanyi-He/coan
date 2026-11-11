import { getTranslations } from "next-intl/server";

export default async function Loading() {
  const t = await getTranslations("common");
  return (
    <div className="l-container l-section" role="status" aria-busy="true">
      <span className="u-visually-hidden">{t("loading")}</span>
      <div className="c-skeleton" style={{ height: 48, width: "40%" }} />
      <div className="c-skeleton" style={{ height: 20, width: "60%", marginTop: 16 }} />
      <div className="c-skeleton" style={{ height: 240, marginTop: 40 }} />
    </div>
  );
}
