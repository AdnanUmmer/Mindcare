import type { Metadata } from "next";

import { PrivacyCentre } from "./privacy-centre";

export const metadata: Metadata = { title: "Your data" };

export default function PrivacyPage() {
  return <PrivacyCentre />;
}
