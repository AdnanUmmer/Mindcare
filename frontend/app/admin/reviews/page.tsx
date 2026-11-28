import type { Metadata } from "next";

import { AdminReviews } from "./admin-reviews";

export const metadata: Metadata = { title: "Reviews" };

export default function Page() {
  return <AdminReviews />;
}
