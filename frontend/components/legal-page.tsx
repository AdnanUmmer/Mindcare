import Link from "next/link";

import { COMPANY, HAS_PLACEHOLDERS } from "@/lib/company";

export interface LegalSection {
  id: string;
  title: string;
  body: React.ReactNode;
}

const OTHER_PAGES = [
  { href: "/terms", label: "Terms of use" },
  { href: "/privacy-policy", label: "Privacy policy" },
  { href: "/refund-policy", label: "Cancellations and refunds" },
  { href: "/contact", label: "Contact us" },
];

/** Shared layout for the legal pages: title, version, contents list and sections. */
export function LegalPage({
  title,
  intro,
  sections,
  path,
}: {
  title: string;
  intro: React.ReactNode;
  sections: LegalSection[];
  path: string;
}) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
      <div className="grid gap-10 lg:grid-cols-[240px_1fr]">
        <nav aria-label="Policies" className="lg:sticky lg:top-24 lg:self-start">
          <ul className="space-y-1 text-sm">
            {OTHER_PAGES.map((p) => (
              <li key={p.href}>
                <Link
                  href={p.href}
                  aria-current={p.href === path ? "page" : undefined}
                  className="block rounded-xl px-3 py-2 text-navy-800 hover:bg-white aria-[current=page]:bg-teal-100 aria-[current=page]:font-semibold aria-[current=page]:text-teal-800"
                >
                  {p.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <article className="min-w-0 rounded-3xl border border-line bg-white p-6 sm:p-10">
          {HAS_PLACEHOLDERS && (
            <p className="mb-6 rounded-xl border border-warn-800/20 bg-warn-100 px-4 py-3 text-sm text-warn-800">
              <strong>Draft, under legal review.</strong> Details in [brackets] are still to be
              filled in, and the wording must be approved by MindCare&apos;s lawyer before launch.
            </p>
          )}
          <h1 className="text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
            {title}
          </h1>
          <p className="mt-2 text-sm text-navy-600">
            Version {COMPANY.policyVersion} · Last updated {COMPANY.lastUpdated}
          </p>
          <div className="mt-6 text-lg leading-relaxed text-navy-800">{intro}</div>

          <nav aria-label="On this page" className="mt-8 rounded-2xl bg-offwhite p-5">
            <p className="text-sm font-semibold text-navy-900">On this page</p>
            <ol className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
              {sections.map((s, i) => (
                <li key={s.id}>
                  <a href={`#${s.id}`} className="text-teal-800 hover:underline">
                    {i + 1}. {s.title}
                  </a>
                </li>
              ))}
            </ol>
          </nav>

          <div className="mt-10 space-y-10">
            {sections.map((s, i) => (
              <section key={s.id} id={s.id} className="scroll-mt-24">
                <h2 className="text-xl font-semibold text-navy-900">
                  {i + 1}. {s.title}
                </h2>
                <div className="legal-body mt-3 space-y-3 leading-relaxed text-navy-800">
                  {s.body}
                </div>
              </section>
            ))}
          </div>
        </article>
      </div>
    </div>
  );
}

/** Bulleted list for legal text. */
export function Points({ items }: { items: React.ReactNode[] }) {
  return (
    <ul className="list-disc space-y-1.5 pl-5">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}
