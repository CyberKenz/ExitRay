"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import type { Lang } from "@/lib/lang";
import { pageCopy } from "@/lib/i18n";

type Props = {
  lang: Lang;
  onLangChange: (lang: Lang) => void;
  hidden?: boolean;
};

const MENU_ID = "nav-menu";
const DESKTOP_MQ = "(min-width: 769px)";

/** Floating glass navigation pill (Synapse spec: top-6, max-w 672px, rounded-full). */
export function NavPill({ lang, onLangChange, hidden = false }: Props) {
  const copy = pageCopy[lang].nav;
  const pathname = usePathname();
  const onSharePage = pathname.startsWith("/s/");

  const [menuOpen, setMenuOpen] = useState(false);
  const [focusWithin, setFocusWithin] = useState(false);
  const navRef = useRef<HTMLElement | null>(null);
  const menuBtnRef = useRef<HTMLButtonElement | null>(null);

  // Hide-on-scroll never applies while the menu is open or focus is inside
  // the nav, so links are never taken out from under the keyboard user.
  const visible = !hidden || menuOpen || focusWithin;

  // Crossing the desktop breakpoint closes the mobile menu.
  useEffect(() => {
    const mq = window.matchMedia(DESKTOP_MQ);
    const onChange = () => {
      if (mq.matches) setMenuOpen(false);
    };
    onChange();
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  // Escape closes the menu and returns focus to the hamburger button.
  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuBtnRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  // Pointerdown outside the nav closes the menu.
  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (target && navRef.current && !navRef.current.contains(target)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [menuOpen]);

  function hrefFor(anchor: string) {
    // Share page has no #scan/#about/#status-line: send them home.
    return onSharePage ? `/#${anchor}` : `#${anchor}`;
  }

  function closeMenu() {
    setMenuOpen(false);
  }

  const menuLinks = [
    { href: hrefFor("about"), label: copy.links.about },
    { href: hrefFor("status-line"), label: copy.links.status },
    { href: "#disclaimer", label: copy.links.disclaimer },
    { href: hrefFor("scan"), label: copy.links.scan },
  ];

  return (
    <nav
      ref={navRef}
      className={`nav-pill ${visible ? "nav-show" : "nav-hide"}`}
      aria-label={copy.ariaLabel}
      inert={!visible}
      onFocus={() => setFocusWithin(true)}
      onBlur={(event) => {
        const next = event.relatedTarget;
        if (!next || !event.currentTarget.contains(next as Node)) {
          setFocusWithin(false);
        }
      }}
    >
      <a className="nav-brand" href={hrefFor("scan")}>
        <Image
          className="nav-logo"
          src="/exitray_logo.png"
          alt="ExitRay"
          width={644}
          height={418}
          priority
        />
      </a>
      <div className="nav-links">
        <a href={hrefFor("scan")}>{copy.links.scan}</a>
        <a href={hrefFor("about")}>{copy.links.about}</a>
        <a href={hrefFor("status-line")}>{copy.links.status}</a>
        <a href="#disclaimer">{copy.links.disclaimer}</a>
      </div>
      <div className="nav-actions">
        <div
          className="lang-toggle"
          role="group"
          aria-label={copy.langGroupLabel}
          data-lang={lang}
        >
          <span className="lang-toggle-thumb" aria-hidden="true" />
          <button
            type="button"
            className="lang-toggle-btn"
            aria-pressed={lang === "en"}
            aria-label={copy.langOptionEn}
            onClick={() => onLangChange("en")}
          >
            EN
          </button>
          <button
            type="button"
            className="lang-toggle-btn"
            aria-pressed={lang === "id"}
            aria-label={copy.langOptionId}
            onClick={() => onLangChange("id")}
          >
            ID
          </button>
        </div>
        <button
          ref={menuBtnRef}
          type="button"
          className="nav-menu-btn"
          aria-label={menuOpen ? copy.menuCloseLabel : copy.menuOpenLabel}
          aria-expanded={menuOpen}
          aria-controls={MENU_ID}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span className="nav-menu-bars" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
        </button>
      </div>

      <div className="nav-menu" id={MENU_ID} hidden={!menuOpen}>
        {menuLinks.map((link) => (
          <a key={link.href} href={link.href} onClick={closeMenu}>
            {link.label}
          </a>
        ))}
      </div>
    </nav>
  );
}
