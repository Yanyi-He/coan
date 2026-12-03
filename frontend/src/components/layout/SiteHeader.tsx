import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { LogoMark } from "@/components/brand/Logo";
import { Link } from "@/i18n/navigation";

import { AccountArea } from "./AccountArea";
import { HeaderTone } from "./HeaderTone";
import { LocaleSwitch } from "./LocaleSwitch";
import { MainNav } from "./MainNav";

export const NAV_ITEMS = [
  { href: "/about", key: "about" },
  { href: "/forum", key: "forum" },
  { href: "/media", key: "media" },
  { href: "/events", key: "events" },
  { href: "/employment", key: "employment" },
  { href: "/language", key: "languageLearning" },
  { href: "/assistant", key: "assistant" },
  { href: "/mentorship", key: "mentorship" },
  { href: "/shop", key: "shop" },
  { href: "/volunteer", key: "volunteer" },
] as const;

/**
 * Fixed bar: 56px, or 72px on wide screens where Donate and Contact sit under the account controls. It is transparent with light text over photographs and red/slate panels
 * (anything marked data-tone="dark"), and paper-coloured with ink text elsewhere.
 */
export async function SiteHeader() {
  const t = await getTranslations("nav");
  const items = NAV_ITEMS.map((i) => ({ href: i.href, label: t(i.key) }));

  return (
    <header className="site-header" data-header data-tone="light">
      <div className="site-header__inner">
        <Link href="/" className="brand" aria-label={t("home")}>
          <LogoMark className="brand__mark" />
          <span className="brand__name" aria-hidden="true">
            COAN
          </span>
        </Link>
        <MainNav items={items} label={t("primary")} />
        <div className="header-actions">
          <div className="header-actions__row">
            <Suspense fallback={null}>
              <LocaleSwitch />
            </Suspense>
            <AccountArea items={items} />
          </div>
          {/* Second row on wide screens; inside the menu sheet when the nav collapses */}
          <div className="header-utility hide-mobile">
            <Link href="/donate" className="header-utility__link">{t("donate")}</Link>
            <Link href="/contact" className="header-utility__link">{t("contact")}</Link>
          </div>
        </div>
      </div>
      <HeaderTone />
    </header>
  );
}
