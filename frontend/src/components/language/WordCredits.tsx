import { useTranslations } from "next-intl";

import { WORD_ATLAS_REPO } from "@/content/language";

export function WordCredits() {
  const t = useTranslations("words");
  return (
    <p className="pr-credit">
      {t("excerpt")}{" "}
      <a className="text-link" href={WORD_ATLAS_REPO} translate="no">
        Word Atlas contributors（词光）
      </a>
      {" · "}
      <a className="text-link" rel="license" href="https://creativecommons.org/licenses/by/4.0/">
        CC BY 4.0
      </a>
      {" · "}{t("voices")}{" "}
      <a className="text-link" href="https://huggingface.co/hexgrad/Kokoro-82M" translate="no">
        Kokoro
      </a>
    </p>
  );
}
