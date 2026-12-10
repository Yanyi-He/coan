import { getLocale, getTranslations } from "next-intl/server";

import { SOCIAL, SOCIAL_GLYPHS, type SocialKey } from "@/content/social";

function Glyph({ name }: { name: SocialKey }) {
  const g = SOCIAL_GLYPHS[name];
  return (
    <svg viewBox={g.viewBox} width="20" height="20" aria-hidden="true" focusable="false">
      <path fill="currentColor" d={g.d} />
    </svg>
  );
}

/** Footer row of social icons. Accounts without an address are shown, but not as links. */
export async function SocialLinks() {
  const [t, locale] = await Promise.all([getTranslations("footer.social"), getLocale()]);
  const accounts = SOCIAL.filter((a) => !a.locales || a.locales.includes(locale));
  return (
    <ul className="social-links" aria-label={t("label")}>
      {accounts.map(({ key, href }) => (
        <li key={key}>
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer me" aria-label={t(key)} title={t(key)}>
              <Glyph name={key} />
            </a>
          ) : (
            <span className="social-links__pending" role="img" aria-label={t("notYet", { name: t(key) })} title={t("notYet", { name: t(key) })}>
              <Glyph name={key} />
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}
