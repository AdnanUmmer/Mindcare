import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { SessionRoom } from "./session-room";

export const metadata: Metadata = { title: "Session" };

export default function SessionPage() {
  return (
    <Suspense fallback={<Loading />}>
      <SessionRoom />
    </Suspense>
  );
}
