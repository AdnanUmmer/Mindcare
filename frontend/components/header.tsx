"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { api } from "@/lib/api";
import { gateFor } from "@/lib/routing";
import { useSession } from "@/lib/session";
import type { Role } from "@/lib/types";

type NavItem = { href: string; label: string };

const VISITOR_NAV: NavItem[] = [
  { href: "/doctors", label: "Find a doctor" },
  { href: "/#how-it-works", label: "How it works" },
  { href: "/#safety", label: "Safety and privacy" },
  { href: "/#faq", label: "FAQ" },
  { href: "/register/doctor", label: "For doctors" },
];

const NAV: Record<Role, NavItem[]> = {
  client: [
    { href: "/doctors", label: "Find a doctor" },
    { href: "/client/bookings", label: "My sessions" },
    { href: "/client/profile", label: "Preferences" },
    { href: "/privacy", label: "Your data" },
  ],
  doctor: [
    { href: "/doctor/sessions", label: "Sessions" },
    { href: "/doctor", label: "Profile" },
    { href: "/doctor/availability", label: "Availability" },
    { href: "/doctor/calendar", label: "Calendar" },
    { href: "/doctor/reviews", label: "Reviews" },
    { href: "/doctor/earnings", label: "Earnings" },
    { href: "/privacy", label: "Your data" },
  ],
  admin: [
    { href: "/admin/doctors", label: "Verification" },
    { href: "/admin/clients", label: "Clients" },
    { href: "/admin/bookings", label: "Sessions" },
    { href: "/admin/reviews", label: "Reviews" },
    { href: "/admin/data-requests", label: "Data requests" },
    { href: "/admin/reports", label: "Reports" },
    { href: "/admin/settings", label: "Settings" },
    { href: "/admin/audit-log", label: "Audit log" },
  ],
};

export function Logo() {
  return (
    <Link
      href="/"
      className="flex items-center gap-2 text-lg font-semibold tracking-tight text-navy-900"
    >
      <span
        aria-hidden
        className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-700 to-mint-400 text-white"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5 fill-none stroke-current" strokeWidth={2}>
          <path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10Z" />
        </svg>
      </span>
      <span>
        Mind<span className="text-teal-700">Care</span>
      </span>
    </Link>
  );
}

/** Shown for a moment while the header (which depends on the URL) loads. */
export function HeaderPlaceholder() {
  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-[61px] max-w-6xl items-center px-4 sm:px-6">
        <Logo />
      </div>
    </header>
  );
}

export function SiteHeader() {
  const { me, loading } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  // Role navigation only once fully signed in (MFA done); visitors get the public menu.
  const signedIn = me && gateFor(me, [me.role]) === null;
  const nav = signedIn ? NAV[me.role] : me ? [] : VISITOR_NAV;

  async function onLogout() {
    try {
      await api("/auth/logout/", { method: "POST" });
    } finally {
      // A full page load, not a client-side hop: it wipes everything held in memory
      // (worth it on a shared phone), and the private page never re-renders signed out,
      // which would bounce to the login screen instead of home.
      window.location.replace("/");
    }
  }

  const isActive = (href: string) =>
    !href.includes("#") && (pathname === href || pathname.startsWith(`${href}/`));

  const account = loading ? null : me ? (
    <button
      type="button"
      onClick={onLogout}
      className="rounded-xl px-3 py-2 text-sm font-semibold text-teal-800 hover:bg-teal-100"
    >
      Log out
    </button>
  ) : (
    <div className="flex items-center gap-2 text-sm font-semibold">
      <Link href="/login" className="rounded-xl px-3 py-2 text-teal-800 hover:bg-teal-100">
        Log in
      </Link>
      <Link
        href="/doctors"
        className="rounded-xl bg-teal-700 px-4 py-2 text-white shadow-sm hover:bg-teal-800"
      >
        Book a session
      </Link>
    </div>
  );

  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3 sm:px-6">
        <Logo />
        <nav aria-label="Main" className="hidden flex-1 items-center gap-1 text-sm lg:flex">
          {nav.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive(item.href) ? "page" : undefined}
              className="rounded-xl px-3 py-2 text-navy-800 hover:bg-offwhite hover:text-teal-800 aria-[current=page]:bg-teal-100 aria-[current=page]:text-teal-800"
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto hidden lg:block">{account}</div>
        <button
          type="button"
          className="ml-auto rounded-xl p-2 text-navy-800 hover:bg-offwhite lg:hidden"
          aria-expanded={open}
          aria-controls="mobile-menu"
          onClick={() => setOpen((o) => !o)}
        >
          <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
          <svg
            aria-hidden
            viewBox="0 0 24 24"
            className="h-6 w-6 fill-none stroke-current"
            strokeWidth={2}
          >
            {open ? <path d="M6 6l12 12M18 6 6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
          </svg>
        </button>
      </div>
      {open && (
        <div id="mobile-menu" className="border-t border-line bg-white px-4 pb-4 lg:hidden">
          <nav aria-label="Main" className="flex flex-col py-2 text-sm">
            {nav.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setOpen(false)}
                className="rounded-xl px-3 py-2.5 text-navy-800 hover:bg-offwhite"
              >
                {item.label}
              </Link>
            ))}
          </nav>
          {account}
        </div>
      )}
    </header>
  );
}
