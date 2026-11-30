import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { Suspense } from "react";

import { DemoBanner } from "@/components/demo-banner";
import { HeaderPlaceholder, SiteHeader } from "@/components/header";
import { PageFrame } from "@/components/page-frame";
import { SiteFooter } from "@/components/site-footer";
import { SessionProvider } from "@/lib/session";
import { ALLOW_INDEXING, SITE_URL } from "@/lib/site";

import "./globals.css";

// next/font downloads the font at build time and serves it from this site,
// so visitors' browsers never contact Google.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

const DESCRIPTION =
  "Private video and chat sessions with verified psychologists, counsellors and psychiatrists, in your language. Online therapy made for India.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "MindCare: online therapy in your language", template: "%s · MindCare" },
  description: DESCRIPTION,
  applicationName: "MindCare",
  openGraph: {
    type: "website",
    siteName: "MindCare",
    locale: "en_IN",
    title: "MindCare: online therapy in your language",
    description: DESCRIPTION,
  },
  // Off until launch (ALLOW_INDEXING=true). Private pages are also blocked in robots.ts.
  robots: ALLOW_INDEXING ? { index: true, follow: true } : { index: false, follow: false },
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
          <DemoBanner />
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
