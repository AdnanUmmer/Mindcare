import Link from "next/link";

import { EMERGENCY, HELPLINES } from "./crisis";
import { Logo } from "./logo";

const COLUMNS: { title: string; links: { href: string; label: string }[] }[] = [
  {
    title: "For clients",
    links: [
      { href: "/doctors", label: "Find a doctor" },
      { href: "/#how-it-works", label: "How it works" },
      { href: "/#pricing", label: "Prices and cancellations" },
      { href: "/#faq", label: "Questions" },
    ],
  },
  {
    title: "For doctors",
    links: [
      { href: "/register/doctor", label: "Join MindCare" },
      { href: "/login", label: "Doctor log in" },
    ],
  },
  {
    title: "Company",
    links: [
      { href: "/contact", label: "Contact us" },
      { href: "/terms", label: "Terms of use" },
      { href: "/privacy-policy", label: "Privacy policy" },
      { href: "/refund-policy", label: "Cancellations and refunds" },
      { href: "/privacy", label: "Your data" },
    ],
  },
];

export function SiteFooter() {
  return (
    <footer className="mt-20 bg-navy-900 text-white/80">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div className="space-y-4">
          <Logo tone="dark" />
          <p className="max-w-xs text-sm leading-relaxed">
            Verified psychologists, counsellors and psychiatrists, in your language, by video or
            chat. Made in India, for India.
          </p>
        </div>
        {COLUMNS.map((col) => (
          <div key={col.title}>
            <h2 className="text-sm font-semibold text-white">{col.title}</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {col.links.map((l) => (
                <li key={l.label}>
                  <Link href={l.href} className="hover:text-white hover:underline">
                    {l.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-white/10">
        <div className="mx-auto max-w-6xl space-y-2 px-4 py-6 text-sm sm:px-6">
          <p>
            <span className="font-semibold text-white">Not for emergencies.</span> In a crisis call{" "}
            <a className="font-semibold text-white underline" href={`tel:${EMERGENCY.tel}`}>
              {EMERGENCY.number}
            </a>{" "}
            or {HELPLINES[0].name.replace(" (24/7, free)", "")} on{" "}
            <a className="font-semibold text-white underline" href={`tel:${HELPLINES[0].tel}`}>
              {HELPLINES[0].number}
            </a>{" "}
            (free, 24/7).
          </p>
          <p className="text-white/60">© MindCare</p>
        </div>
      </div>
    </footer>
  );
}
