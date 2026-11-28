import type { Metadata } from "next";

import { PageTitle } from "@/components/ui";

import { RegisterForm } from "../register-form";

export const metadata: Metadata = { title: "Join as a doctor" };

export default function DoctorRegisterPage() {
  return (
    <div className="mx-auto max-w-md space-y-6">
      <PageTitle
        title="Join MindCare as a doctor"
        intro="After you sign up you'll set up two-step sign-in, then add your credentials for our team to verify."
      />
      <RegisterForm kind="doctor" />
    </div>
  );
}
