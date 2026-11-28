import type { Metadata } from "next";

import { AdminClients } from "./clients";

export const metadata: Metadata = { title: "Clients" };

export default function Page() {
  return <AdminClients />;
}
