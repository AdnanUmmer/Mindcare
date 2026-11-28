"use client";

import Link from "next/link";

import { CrisisLine } from "@/components/crisis";
import { BrandMark } from "@/components/logo";

/**
 * Shown if a page crashes. Never shows the error itself to the user: it could contain
 * details we don't want on screen. The digest is a reference our logs can match.
 */
export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center gap-5 px-4 py-20 text-center">
      <BrandMark size={88} />
      <h1 className="text-3xl font-semibold tracking-tight text-navy-900">Something went wrong</h1>
      <p className="text-navy-600">
        Sorry, this page didn&apos;t load properly. Please try again. If you were booking or paying,
        nothing is charged twice: check My sessions before paying again.
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <button
          type="button"
          onClick={reset}
          className="rounded-xl bg-teal-700 px-5 py-2.5 font-semibold text-white hover:bg-teal-800"
        >
          Try again
        </button>
        <Link
          href="/"
          className="rounded-xl px-5 py-2.5 font-semibold text-teal-800 ring-1 ring-teal-700/40 hover:bg-teal-100"
        >
          Home
        </Link>
      </div>
      {error.digest && <p className="text-xs text-navy-600">Reference: {error.digest}</p>}
      <CrisisLine />
    </div>
  );
}
