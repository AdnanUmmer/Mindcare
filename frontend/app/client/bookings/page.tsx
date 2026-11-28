import type { Metadata } from "next";

import { BookingList } from "./booking-list";

export const metadata: Metadata = { title: "My sessions" };

export default function BookingsPage() {
  return <BookingList />;
}
