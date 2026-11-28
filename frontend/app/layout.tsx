import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { HelplineFooter } from "@/components/crisis";
import { SiteHeader } from "@/components/header";
import { SessionProvider } from "@/lib/session";

import "./globals.css";

// next/font downloads the font at build time and serves it from this site,
// so visitors' browsers never contact Google.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "MindCare", template: "%s · MindCare" },
  description: "Talk to a verified psychologist, counsellor or psychiatrist in your language.",
  // Signed-in pages are private. Keep the whole app out of search engines until the
  // public pages are designed.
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
          <SiteHeader />
          <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6 sm:py-12">
            {children}
          </main>
          <HelplineFooter />
        </SessionProvider>
      </body>
    </html>
  );
}
