import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { BookingDetail } from "./booking-detail";

export const metadata: Metadata = { title: "Session" };

export default function BookingPage() {
  return (
    <Suspense fallback={<Loading />}>
      <BookingDetail />
    </Suspense>
  );
}
