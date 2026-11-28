import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { Review } from "./review";

export const metadata: Metadata = { title: "Review doctor" };

export default function ReviewPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Review />
    </Suspense>
  );
}
