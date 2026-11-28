import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { DoctorDetail } from "./doctor-detail";

// A generic title: the doctor's name stays out of browser history titles.
export const metadata: Metadata = { title: "Doctor profile" };

export default function DoctorPage() {
  return (
    <Suspense fallback={<Loading />}>
      <DoctorDetail />
    </Suspense>
  );
}
