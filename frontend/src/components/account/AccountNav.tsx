"use client";

import { useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

const ITEMS = [
  { href: "/account", key: "dashboard" },
  { href: "/account/events", key: "myEvents" },
  { href: "/account/orders", key: "orders" },
  { href: "/mentorship/matches", key: "myMentorship" },
  { href: "/messages", key: "messages" },
  { href: "/account/settings", key: "settings" },
] as const;

export function AccountNav() {
  const t = useTranslations("nav");
  const pathname = usePathname();
  return (
    <nav className="c-tabs account-nav" aria-label={t("account")}>
      {ITEMS.map((i) => (
        <Link key={i.href} href={i.href} aria-current={pathname === i.href ? "page" : undefined}>
          {t(i.key)}
        </Link>
      ))}
    </nav>
  );
}
