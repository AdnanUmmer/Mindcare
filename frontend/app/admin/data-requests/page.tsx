import type { Metadata } from "next";

import { AdminDataRequests } from "./admin-data-requests";

export const metadata: Metadata = { title: "Data requests" };

export default function Page() {
  return <AdminDataRequests />;
}
