import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { Suspense } from "react";

import { HeaderPlaceholder, SiteHeader } from "@/components/header";
import { PageFrame } from "@/components/page-frame";
import { SiteFooter } from "@/components/site-footer";
import { SessionProvider } from "@/lib/session";

import "./globals.css";

// next/font downloads the font at build time and serves it from this site,
// so visitors' browsers never contact Google.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "MindCare", template: "%s · MindCare" },
  description: "Talk to a verified psychologist, counsellor or psychiatrist in your language.",
  // Keep the whole app out of search engines until launch (real doctors, legal pages).
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2"
        >
          Skip to content
        </a>
        <SessionProvider>
          {/* Both read the current URL, which is only known at request time. */}
          <Suspense fallback={<HeaderPlaceholder />}>
            <SiteHeader />
          </Suspense>
          <Suspense fallback={<main id="main" className="w-full flex-1" />}>
            <PageFrame>{children}</PageFrame>
          </Suspense>
          <SiteFooter />
        </SessionProvider>
      </body>
    </html>
  );
}
