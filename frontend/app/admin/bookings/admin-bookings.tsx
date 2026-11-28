"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, rupees } from "@/lib/format";
import { BOOKING_STATUS_LABELS_NEUTRAL } from "@/lib/labels";
import type { AdminBooking, BookingStatus } from "@/lib/types";

const FILTERS: { status: BookingStatus | ""; label: string }[] = [
  { status: "", label: "All" },
  { status: "confirmed", label: "Confirmed" },
  { status: "completed", label: "Completed" },
  { status: "cancelled_client", label: "Cancelled by client" },
  { status: "cancelled_doctor", label: "Cancelled by doctor" },
  { status: "no_show_client", label: "Client didn't join" },
  { status: "pending_payment", label: "Awaiting payment" },
];

export function AdminBookings() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const [status, setStatus] = useState<BookingStatus | "">("");
  const [items, setItems] = useState<AdminBooking[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setItems(null);
    api<AdminBooking[]>(`/admin/bookings/${status ? `?status=${status}` : ""}`)
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load sessions."));
  }, [status]);

  return (
    <div className="space-y-6">
      <PageTitle
        title="Sessions"
        intro="Bookings, payments and refunds. Session content and notes are never shown here."
      />
      <div role="tablist" aria-label="Filter by status" className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.label}
            role="tab"
            type="button"
            aria-selected={status === f.status}
            onClick={() => setStatus(f.status)}
            className={`rounded-full border px-4 py-1.5 text-sm ${
              status === f.status
                ? "border-teal-700 bg-teal-100 font-semibold text-navy-900"
                : "border-line bg-white text-navy-800"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {!items && !error && <Loading />}
      {items && items.length === 0 && <p className="text-navy-600">No sessions.</p>}
      {items && items.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line bg-offwhite text-navy-800">
              <tr>
                <th scope="col" className="px-4 py-3 font-semibold">
                  When
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Doctor
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Status
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Fee
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Refunded
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Settled
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {items.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-3">
                    <Link
                      href={`/admin/bookings/${b.id}`}
                      className="font-semibold text-teal-800 underline"
                    >
                      {formatDateTime(b.start_at)}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-navy-800">{b.doctor_name}</td>
                  <td className="px-4 py-3">
                    <StatusPill>{BOOKING_STATUS_LABELS_NEUTRAL[b.status]}</StatusPill>
                  </td>
                  <td className="px-4 py-3 text-navy-800">{rupees(b.fee_paise)}</td>
                  <td className="px-4 py-3 text-navy-800">
                    {b.refund_paise ? rupees(b.refund_paise) : "None"}
                  </td>
                  <td className="px-4 py-3 text-navy-600">
                    {b.settled_at ? "Yes" : b.status === "confirmed" ? "Open" : "Pending"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
