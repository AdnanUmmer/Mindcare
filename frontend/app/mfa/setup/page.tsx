import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { MfaSetup } from "./mfa-setup";

export const metadata: Metadata = { title: "Set up two-step sign-in" };

export default function MfaSetupPage() {
  return (
    <div className="mx-auto max-w-lg">
      <Suspense fallback={<Loading />}>
        <MfaSetup />
      </Suspense>
    </div>
  );
}
