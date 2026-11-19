import { getTranslations } from "next-intl/server";

import { LogoOutline } from "@/components/brand/Logo";
import { Link } from "@/i18n/navigation";

import { NewsletterForm } from "./NewsletterForm";
import { SocialLinks } from "./SocialLinks";

/** Full-height red panel: link columns top right, the slogan large at the bottom left. */
export async function SiteFooter() {
  const t = await getTranslations("footer");
  const nav = await getTranslations("nav");
  const year = new Date().getFullYear();

  return (
    <footer className="site-footer" data-tone="dark">
      <LogoOutline className="site-footer__mark" />
      <div className="g-wrap site-footer__grid">
        <nav className="site-footer__col" aria-labelledby="f-org">
          <h2 id="f-org" className="t-label">{t("organization")}</h2>
          <ul>
            <li><Link href="/about">{nav("about")}</Link></li>
            <li><Link href="/volunteer">{t("volunteer")}</Link></li>
            <li><Link href="/stories">{t("stories")}</Link></li>
            <li><Link href="/contact">{t("contact")}</Link></li>
            <li><Link href="/donate">{t("donate")}</Link></li>
          </ul>
        </nav>
        <nav className="site-footer__col" aria-labelledby="f-programs">
          <h2 id="f-programs" className="t-label">{t("programs")}</h2>
          <ul>
            <li><Link href="/forum">{nav("forum")}</Link></li>
            <li><Link href="/events">{nav("events")}</Link></li>
            <li><Link href="/employment">{nav("employment")}</Link></li>
            <li><Link href="/assistant">{nav("assistant")}</Link></li>
            <li><Link href="/mentorship">{nav("mentorship")}</Link></li>
            <li><Link href="/shop">{nav("shop")}</Link></li>
            <li><Link href="/shop/donate">{t("donateItems")}</Link></li>
          </ul>
        </nav>
        <div className="site-footer__col">
          <h2 className="t-label">{t("newsletterTitle")}</h2>
          <p className="site-footer__note">{t("newsletterLead")}</p>
          <NewsletterForm />
          <SocialLinks />
        </div>

        <p className="site-footer__slogan">{t("slogan")}</p>
        <p className="site-footer__about">{t("about")}</p>

        <p className="site-footer__ack">{t("acknowledgement")}</p>
        <div className="site-footer__bottom">
          <span>{t("rights", { year })}</span>
          <span className="site-footer__legal">
            <Link href="/about#privacy">{t("privacy")}</Link>
            <Link href="/about#terms">{t("terms")}</Link>
            <Link href="/about#accessibility">{t("accessibility")}</Link>
            <Link href="/credits">{t("credits")}</Link>
          </span>
        </div>
      </div>
    </footer>
  );
}
