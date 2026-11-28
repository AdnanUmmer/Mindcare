"use client";

import { usePathname } from "next/navigation";

/** Public marketing and directory pages lay out their own full-width sections. */
function isFullBleed(pathname: string): boolean {
  return pathname === "/" || pathname === "/doctors" || pathname.startsWith("/doctors/");
}

export function PageFrame({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  if (isFullBleed(pathname)) {
    return (
      <main id="main" className="w-full flex-1">
        {children}
      </main>
    );
  }
  return (
    <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6 sm:py-12">
      {children}
    </main>
  );
}
