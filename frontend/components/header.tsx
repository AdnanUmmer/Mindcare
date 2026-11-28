"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { gateFor } from "@/lib/routing";
import { useSession } from "@/lib/session";
import type { Role } from "@/lib/types";

const NAV: Record<Role, { href: string; label: string }[]> = {
  client: [
    { href: "/client/search", label: "Find a doctor" },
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

export function SiteHeader() {
  const { me, loading, logout } = useSession();
  const router = useRouter();
  // Only show role navigation once the user is fully signed in (MFA done).
  const nav = me && gateFor(me, [me.role]) === null ? NAV[me.role] : [];

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-4 sm:px-6">
        <Link href="/" className="text-lg font-semibold tracking-tight text-navy-900">
          Mind<span className="text-teal-700">Care</span>
        </Link>
        <nav aria-label="Main" className="flex flex-1 flex-wrap gap-x-5 gap-y-1 text-sm">
          {nav.map((item) => (
            <Link key={item.href} href={item.href} className="text-navy-800 hover:text-teal-800">
              {item.label}
            </Link>
          ))}
        </nav>
        {!loading &&
          (me ? (
            <button
              type="button"
              onClick={onLogout}
              className="text-sm font-semibold text-teal-800 hover:underline"
            >
              Log out
            </button>
          ) : (
            <div className="flex gap-4 text-sm font-semibold">
              <Link href="/login" className="text-teal-800 hover:underline">
                Log in
              </Link>
              <Link href="/register" className="text-teal-800 hover:underline">
                Sign up
              </Link>
            </div>
          ))}
      </div>
    </header>
  );
}
