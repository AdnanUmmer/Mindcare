import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { VerifyEmail } from "./verify";

export const metadata: Metadata = { title: "Confirm your email" };

export default function Page() {
  return (
    <div className="mx-auto max-w-md">
      <Suspense fallback={<Loading />}>
        <VerifyEmail />
      </Suspense>
    </div>
  );
}
