"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useEffect, useRef, useState } from "react";

import { LogoMark } from "@/components/brand/Logo";
import { Avatar } from "@/components/ui/Avatar";
import { Icon } from "@/components/ui/Icon";
import { Link, usePathname } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { ownName } from "@/lib/names";
import { useClearSession, useSession } from "@/lib/useSession";
import { logoutAction } from "@/server/actions/auth";

import { LocaleSwitch } from "./LocaleSwitch";

interface Unread {
  notifications: number;
  messages: number;
}

export function AccountArea({ items }: { items: { href: string; label: string }[] }) {
  const locale = useLocale();
  const t = useTranslations("nav");
  const { user, loading } = useSession();
  const clearSession = useClearSession();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLDialogElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);

  const unread = useQuery({
    queryKey: ["unread"],
    queryFn: () => api<Unread>("/notifications/unread-count"),
    enabled: Boolean(user),
    refetchInterval: 30_000,
  });

  useEffect(() => {
    setMenuOpen(false);
    setSheetOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  // The full-screen menu is a modal <dialog>: the browser traps focus, makes the page
  // behind it inert and closes it on Escape.
  useEffect(() => {
    const dialog = sheetRef.current;
    if (!dialog) return;
    if (sheetOpen && !dialog.open) dialog.showModal();
    if (!sheetOpen && dialog.open) {
      dialog.close();
      toggleRef.current?.focus();
    }
  }, [sheetOpen]);

  const next = encodeURIComponent(pathname);
  const isCurrent = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  return (
    <>
      {loading ? null : user ? (
        <>
          <Link href="/account" className="points-pill hide-small" title={t("points")}>
            <svg viewBox="0 0 16 16" aria-hidden="true">
              <path fill="currentColor" d="M8 1l2 4.6 5 .5-3.8 3.3 1.1 4.9L8 11.8 3.7 14.3l1.1-4.9L1 6.1l5-.5z" />
            </svg>
            {user.points?.balance ?? 0}
          </Link>
          <Link href="/messages" className="icon-btn hide-mobile" aria-label={t("messages")}>
            <Icon name="chat" />
            {unread.data?.messages ? <span className="count">{unread.data.messages}</span> : null}
          </Link>
          <Link href="/notifications" className="icon-btn" aria-label={t("notifications")}>
            <Icon name="bell" />
            {unread.data?.notifications ? <span className="count">{unread.data.notifications}</span> : null}
          </Link>
          <div className="user-menu hide-mobile" ref={menuRef}>
            <button type="button" aria-expanded={menuOpen} aria-haspopup="menu" onClick={() => setMenuOpen((o) => !o)}>
              <Avatar name={ownName(user, locale)} src={user.avatar} />
              <span className="u-visually-hidden">{t("account")}</span>
            </button>
            {menuOpen ? (
              <div className="user-menu__panel" role="menu">
                <div className="user-menu__head">
                  <strong>{ownName(user, locale)}</strong>
                  <div className="t-meta">@{user.username}</div>
                </div>
                <Link role="menuitem" href="/account">{t("dashboard")}</Link>
                <Link role="menuitem" href={`/u/${user.username}`}>{t("profile")}</Link>
                <Link role="menuitem" href="/account/events">{t("myEvents")}</Link>
                <Link role="menuitem" href="/account/orders">{t("orders")}</Link>
                <Link role="menuitem" href="/mentorship/matches">{t("myMentorship")}</Link>
                <Link role="menuitem" href="/account/settings">{t("settings")}</Link>
                <form action={logoutAction} onSubmit={clearSession}>
                  <button role="menuitem" type="submit">{t("logout")}</button>
                </form>
              </div>
            ) : null}
          </div>
        </>
      ) : (
        <>
          <Link href={`/login?next=${next}`} className="header-link hide-mobile">
            {t("login")}
          </Link>
          <Link href="/register" className="c-btn c-btn--action c-btn--sm header-cta">{t("register")}</Link>
        </>
      )}
      <button
        ref={toggleRef}
        type="button"
        className="nav-toggle"
        aria-expanded={sheetOpen}
        aria-controls="site-menu"
        onClick={() => setSheetOpen(true)}
      >
        <Icon name="menu" size={18} />
        <span>{t("menuShort")}</span>
      </button>

      <dialog
        id="site-menu"
        ref={sheetRef}
        className="menu-sheet"
        aria-label={t("primary")}
        data-tone="dark"
        onClose={() => setSheetOpen(false)}
        onCancel={() => setSheetOpen(false)}
      >
        <div className="menu-sheet__bar">
          <Link href="/" className="brand brand--on-dark" aria-label={t("home")}>
            <LogoMark className="brand__mark" />
            <span className="brand__name" aria-hidden="true">COAN</span>
          </Link>
          <button type="button" className="nav-toggle nav-toggle--close" onClick={() => setSheetOpen(false)}>
            <Icon name="close" size={18} />
            <span>{t("closeShort")}</span>
          </button>
        </div>
        {/* Close as soon as a link is chosen, including the page we are already on. */}
        <div
          className="menu-sheet__body"
          onClick={(e) => (e.target as HTMLElement).closest("a") && setSheetOpen(false)}
        >
          <nav aria-label={t("primary")}>
            <ul className="menu-sheet__links">
              {items.map((item) => (
                <li key={item.href}>
                  <Link href={item.href} aria-current={isCurrent(item.href) ? "page" : undefined}>
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <div className="menu-sheet__side">
            <h2 className="t-label">{t("account")}</h2>
            <ul className="menu-sheet__list">
              {user ? (
                <>
                  <li><Link href="/account">{t("dashboard")}</Link></li>
                  <li><Link href="/messages">{t("messages")}</Link></li>
                  <li><Link href="/notifications">{t("notifications")}</Link></li>
                  <li>
                    <form action={logoutAction} onSubmit={clearSession}>
                      <button type="submit">{t("logout")}</button>
                    </form>
                  </li>
                </>
              ) : (
                <>
                  <li><Link href={`/login?next=${next}`}>{t("login")}</Link></li>
                  <li><Link href="/register">{t("join")}</Link></li>
                </>
              )}
            </ul>
            <h2 className="t-label">{t("more")}</h2>
            <ul className="menu-sheet__list">
              <li><Link href="/donate">{t("donate")}</Link></li>
              <li><Link href="/contact">{t("contact")}</Link></li>
            </ul>
            <h2 className="t-label">{t("language")}</h2>
            <Suspense fallback={null}>
              <LocaleSwitch className="lang-switch lang-switch--sheet" />
            </Suspense>
          </div>
        </div>
      </dialog>
    </>
  );
}
