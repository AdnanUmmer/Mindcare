import type { Metadata } from "next";
import Link from "next/link";

import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Sign up" };

export default function RegisterChooser() {
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageTitle title="Create your account" />
      <div className="grid gap-4 sm:grid-cols-2">
        <Link
          href="/register/client"
          className="rounded-2xl border border-line bg-white p-6 hover:border-teal-700"
        >
          <h2 className="font-semibold text-navy-900">I&apos;m looking for support</h2>
          <p className="mt-1 text-sm text-navy-600">
            Find a doctor who speaks your language and book a session.
          </p>
        </Link>
        <Link
          href="/register/doctor"
          className="rounded-2xl border border-line bg-white p-6 hover:border-teal-700"
        >
          <h2 className="font-semibold text-navy-900">I&apos;m a mental health professional</h2>
          <p className="mt-1 text-sm text-navy-600">
            Psychologists, counsellors and psychiatrists. We verify every profile.
          </p>
        </Link>
      </div>
    </div>
  );
}
