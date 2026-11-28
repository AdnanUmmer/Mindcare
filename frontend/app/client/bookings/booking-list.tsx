"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { CrisisBanner } from "@/components/crisis";
import { RequireRole } from "@/components/guard";
import { ButtonLink, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, rupees } from "@/lib/format";
import { BOOKING_STATUS_LABELS } from "@/lib/labels";
import type { ClientBooking } from "@/lib/types";

export function BookingList() {
  return <RequireRole roles={["client"]}>{() => <BookingListInner />}</RequireRole>;
}

/** Split into upcoming (soonest first) and past (latest first). Exported for tests. */
export function splitBookings(items: ClientBooking[], now: Date = new Date()) {
  const upcoming = items
    .filter(
      (b) =>
        new Date(b.end_at) > now && (b.status === "confirmed" || b.status === "pending_payment"),
    )
    .sort((a, b) => a.start_at.localeCompare(b.start_at));
  const ids = new Set(upcoming.map((b) => b.id));
  const past = items
    .filter((b) => !ids.has(b.id) && b.status !== "expired")
    .sort((a, b) => b.start_at.localeCompare(a.start_at));
  return { upcoming, past };
}

function BookingListInner() {
  const [items, setItems] = useState<ClientBooking[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<ClientBooking[]>("/client/bookings/")
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load sessions."));
  }, []);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!items) return <Loading />;
  const { upcoming, past } = splitBookings(items);

  return (
    <div className="space-y-8">
      <PageTitle title="My sessions" />
      <CrisisBanner />
      <section className="space-y-3" aria-labelledby="upcoming">
        <h2 id="upcoming" className="text-lg font-semibold text-navy-900">
          Upcoming
        </h2>
        {upcoming.length === 0 ? (
          <div className="space-y-3">
            <p className="text-navy-600">No sessions booked.</p>
            <ButtonLink href="/client/search">Find a doctor</ButtonLink>
          </div>
        ) : (
          <BookingRows items={upcoming} />
        )}
      </section>
      {past.length > 0 && (
        <section className="space-y-3" aria-labelledby="past">
          <h2 id="past" className="text-lg font-semibold text-navy-900">
            Past
          </h2>
          <BookingRows items={past} />
        </section>
      )}
    </div>
  );
}

function BookingRows({ items }: { items: ClientBooking[] }) {
  return (
    <ul className="space-y-3">
      {items.map((b) => (
        <li key={b.id} className="rounded-2xl border border-line bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <Link
                href={`/client/bookings/${b.id}`}
                className="font-semibold text-teal-800 underline"
              >
                {formatDateTime(b.start_at)}
              </Link>
              <p className="text-sm text-navy-600">
                {b.session_type === "video" ? "Video" : "Chat"} with {b.doctor.full_name} ·{" "}
                {rupees(b.fee_paise)}
              </p>
            </div>
            <StatusPill tone={b.status === "confirmed" ? "success" : "info"}>
              {BOOKING_STATUS_LABELS[b.status]}
            </StatusPill>
          </div>
        </li>
      ))}
    </ul>
  );
}
