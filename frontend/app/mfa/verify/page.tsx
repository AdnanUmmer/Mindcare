import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { MfaVerify } from "./mfa-verify";

export const metadata: Metadata = { title: "Enter your code" };

export default function MfaVerifyPage() {
  return (
    <div className="mx-auto max-w-md">
      <Suspense fallback={<Loading />}>
        <MfaVerify />
      </Suspense>
    </div>
  );
}
