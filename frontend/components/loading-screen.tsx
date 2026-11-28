"use client";

import { useEffect, useState } from "react";

import { CrisisLine } from "./crisis";

const SLOW_AFTER_MS = 8000;

/**
 * The full-page loading state (app/loading.tsx). Calm on purpose: the logo breathes, no
 * spinner or percentage. If it takes a while, say so kindly and keep help in reach.
 */
export function LoadingScreen() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[60vh] flex-col items-center justify-center gap-5 px-4 text-center"
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/mark.png" alt="" width={96} height={53} className="mc-breathe h-auto w-24" />
      <p className="text-lg text-navy-800">Just a moment…</p>
      {slow && (
        <div className="max-w-sm space-y-3 text-sm text-navy-600">
          <p>
            This is taking longer than usual. Please check your internet connection; the page will
            keep trying.
          </p>
          <CrisisLine />
        </div>
      )}
    </div>
  );
}
