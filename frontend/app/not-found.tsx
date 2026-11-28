import type { Metadata } from "next";
import Link from "next/link";

import { CrisisLine } from "@/components/crisis";
import { BrandMark } from "@/components/logo";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center gap-5 px-4 py-20 text-center">
      <BrandMark size={88} />
      <h1 className="text-3xl font-semibold tracking-tight text-navy-900">
        We couldn&apos;t find that page
      </h1>
      <p className="text-navy-600">
        The link may be old or mistyped. Nothing you did is wrong. Here are some places to go
        instead.
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link
          href="/"
          className="rounded-xl bg-teal-700 px-5 py-2.5 font-semibold text-white hover:bg-teal-800"
        >
          Home
        </Link>
        <Link
          href="/doctors"
          className="rounded-xl px-5 py-2.5 font-semibold text-teal-800 ring-1 ring-teal-700/40 hover:bg-teal-100"
        >
          Find a doctor
        </Link>
      </div>
      <CrisisLine />
    </div>
  );
}
