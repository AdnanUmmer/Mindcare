import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading, PageTitle } from "@/components/ui";

import { RegisterForm } from "../register-form";

export const metadata: Metadata = { title: "Sign up" };

export default function ClientRegisterPage() {
  return (
    <div className="mx-auto max-w-md space-y-6">
      <PageTitle
        title="Create your account"
        intro="Your doctor never sees your email or phone number. Everything happens inside MindCare."
      />
      <Suspense fallback={<Loading />}>
        <RegisterForm kind="client" />
      </Suspense>
    </div>
  );
}
