import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { Browse } from "./browse";

export const metadata: Metadata = { title: "Find a doctor" };

export default function Page() {
  return (
    // Browse reads today's date (for the date filter), so it renders per request.
    <Suspense fallback={<Loading />}>
      <Browse />
    </Suspense>
  );
}
