import type { Metadata } from "next";

import { AdminBookings } from "./admin-bookings";

export const metadata: Metadata = { title: "Sessions" };

export default function AdminBookingsPage() {
  return <AdminBookings />;
}
