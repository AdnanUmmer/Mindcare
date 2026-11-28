import type { Metadata } from "next";

import { Availability } from "./availability";

export const metadata: Metadata = { title: "Availability" };

export default function AvailabilityPage() {
  return <Availability />;
}
