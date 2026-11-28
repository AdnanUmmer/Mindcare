import type { Metadata } from "next";
import Link from "next/link";

import { CrisisBanner } from "@/components/crisis";
import { COMPANY, HAS_PLACEHOLDERS } from "@/lib/company";

export const metadata: Metadata = { title: "Contact us" };

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-3xl border border-line bg-white p-6 sm:p-8">
      <h2 className="text-lg font-semibold text-navy-900">{title}</h2>
      <div className="mt-3 space-y-2 text-navy-800">{children}</div>
    </section>
  );
}

export default function ContactPage() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
      {HAS_PLACEHOLDERS && (
        <p className="mb-6 rounded-xl border border-warn-800/20 bg-warn-100 px-4 py-3 text-sm text-warn-800">
          <strong>Draft.</strong> Details in [brackets] are still to be filled in before launch.
        </p>
      )}
      <h1 className="text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
        Contact us
      </h1>
      <p className="mt-3 max-w-2xl text-lg text-navy-600">
        We&apos;re here to help with accounts, bookings and payments. For anything about your care,
        message your doctor from your session page.
      </p>

      <div className="mt-8">
        <CrisisBanner />
      </div>

      <div className="mt-8 grid gap-6 md:grid-cols-2">
        <Card title="Help with your account or a payment">
          <p>
            Email{" "}
            <a
              href={`mailto:${COMPANY.supportEmail}`}
              className="font-semibold text-teal-800 underline"
            >
              {COMPANY.supportEmail}
            </a>
          </p>
          <p>Phone {COMPANY.supportPhone}</p>
          <p className="text-sm text-navy-600">{COMPANY.supportHours}</p>
          <p className="text-sm text-navy-600">
            Please don&apos;t send health details by email. We never need them to help you.
          </p>
        </Card>

        <Card title="Grievance officer">
          <p>
            For complaints, or to use your rights under the Digital Personal Data Protection Act,
            2023:
          </p>
          <p className="font-semibold">{COMPANY.grievanceOfficer.name}</p>
          <p>
            <a
              href={`mailto:${COMPANY.grievanceOfficer.email}`}
              className="font-semibold text-teal-800 underline"
            >
              {COMPANY.grievanceOfficer.email}
            </a>
          </p>
          <p className="text-sm text-navy-600">
            We acknowledge within 48 hours and reply within {COMPANY.grievanceOfficer.responseDays}{" "}
            days. If you&apos;re not satisfied, you can complain to the Data Protection Board of
            India.
          </p>
        </Card>

        <Card title="Company">
          <p className="font-semibold">{COMPANY.legalName}</p>
          <p>{COMPANY.address}</p>
          <p className="text-sm text-navy-600">GSTIN {COMPANY.gstin}</p>
        </Card>

        <Card title="Quick answers">
          <ul className="space-y-1.5">
            <li>
              <Link href="/refund-policy" className="font-semibold text-teal-800 underline">
                Cancellations and refunds
              </Link>
            </li>
            <li>
              <Link href="/#faq" className="font-semibold text-teal-800 underline">
                Frequently asked questions
              </Link>
            </li>
            <li>
              <Link href="/privacy" className="font-semibold text-teal-800 underline">
                Get a copy of, correct or delete your data
              </Link>
            </li>
            <li>
              <Link href="/register/doctor" className="font-semibold text-teal-800 underline">
                Join as a professional
              </Link>
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
