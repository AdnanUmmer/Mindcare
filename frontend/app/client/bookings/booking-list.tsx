"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { CrisisBanner } from "@/components/crisis";
import { RequireRole } from "@/components/guard";
import { ButtonLink, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { useSession } from "@/lib/session";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, formatTime, rupees } from "@/lib/format";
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
  const { me } = useSession();

  useEffect(() => {
    api<ClientBooking[]>("/client/bookings/")
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load sessions."));
  }, []);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!items) return <Loading />;
  const { upcoming, past } = splitBookings(items);
  const [next, ...later] = upcoming;
  const completed = past.filter((b) => b.status === "completed").length;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <PageTitle
          title={me?.display_name ? `Hello, ${me.display_name}` : "My sessions"}
          intro={
            completed > 0
              ? `You've had ${completed} ${completed === 1 ? "session" : "sessions"} on MindCare.`
              : "Your sessions, all in one place."
          }
        />
        <ButtonLink href="/doctors">Book a session</ButtonLink>
      </div>
      <CrisisBanner />
      <section className="space-y-3" aria-labelledby="upcoming">
        <h2 id="upcoming" className="text-lg font-semibold text-navy-900">
          Upcoming
        </h2>
        {!next ? (
          <div className="space-y-3 rounded-3xl border border-line bg-white p-6">
            <p className="text-navy-800">No sessions booked.</p>
            <p className="text-sm text-navy-600">
              Find someone who speaks your language and pick a time that suits you.
            </p>
            <ButtonLink href="/doctors">Find a doctor</ButtonLink>
          </div>
        ) : (
          <>
            <NextSession booking={next} />
            {later.length > 0 && <BookingRows items={later} />}
          </>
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

function NextSession({ booking }: { booking: ClientBooking }) {
  const unpaid = booking.status === "pending_payment";
  return (
    <div className="rounded-3xl border border-teal-700/30 bg-teal-100/60 p-6">
      <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
        {unpaid ? "Waiting for payment" : "Your next session"}
      </p>
      <p className="mt-2 text-2xl font-semibold text-navy-900">
        {formatDateTime(booking.start_at)}
      </p>
      <p className="mt-1 text-navy-800">
        {booking.session_type === "video" ? "Video call" : "Chat"} with {booking.doctor.full_name},
        until {formatTime(booking.end_at)} (India time)
      </p>
      <div className="mt-4 flex flex-wrap gap-3">
        {unpaid ? (
          <ButtonLink href={`/client/bookings/${booking.id}`}>Finish booking</ButtonLink>
        ) : (
          <ButtonLink href={`/session/${booking.id}`}>Go to session</ButtonLink>
        )}
        <ButtonLink href={`/client/bookings/${booking.id}`} variant="secondary">
          Details
        </ButtonLink>
      </div>
      {!unpaid && (
        <p className="mt-3 text-sm text-navy-600">
          The room opens 10 minutes before the start. No app needed.
        </p>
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
            <div className="flex flex-wrap items-center gap-3">
              {b.can_review && (
                <Link
                  href={`/client/bookings/${b.id}`}
                  className="text-sm font-semibold text-teal-800 underline"
                >
                  Leave a review
                </Link>
              )}
              {b.status === "completed" && (
                <Link
                  href={`/doctors/${b.doctor.id}?type=${b.session_type}`}
                  className="text-sm font-semibold text-teal-800 underline"
                >
                  Book again
                </Link>
              )}
              <StatusPill tone={b.status === "confirmed" ? "success" : "info"}>
                {BOOKING_STATUS_LABELS[b.status]}
              </StatusPill>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
