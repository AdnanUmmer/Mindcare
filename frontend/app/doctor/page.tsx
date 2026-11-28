import type { Metadata } from "next";

import { Onboarding } from "./onboarding";

export const metadata: Metadata = { title: "Your profile" };

export default function DoctorHome() {
  return <Onboarding />;
}
