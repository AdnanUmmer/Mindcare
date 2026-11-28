import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { AdminBookingDetailPage } from "./booking-detail";

export const metadata: Metadata = { title: "Session" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <AdminBookingDetailPage />
    </Suspense>
  );
}
