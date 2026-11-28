import type { Metadata } from "next";

import { Queue } from "./queue";

export const metadata: Metadata = { title: "Doctor verification" };

export default function QueuePage() {
  return <Queue />;
}
