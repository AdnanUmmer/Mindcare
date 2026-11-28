import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { DoctorProfile } from "./profile";

export const metadata: Metadata = { title: "Doctor profile" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DoctorProfile />
    </Suspense>
  );
}
