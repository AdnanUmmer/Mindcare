"use client";

import Link from "next/link";
import { useCallback } from "react";

import type { PublicReview } from "@/components/doctor-reviews";
import { ButtonLink } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, formatTime, istDateKey, rupees } from "@/lib/format";
import type { DoctorBooking } from "@/lib/types";
import { useLoad } from "@/lib/use-load";

/** The approved doctor's day at a glance, at the top of their home page. */
export function DoctorOverview() {
  const fetcher = useCallback(
    () =>
      Promise.all([
        api<DoctorBooking[]>("/doctor/bookings/"),
        api<{ on_hold_paise: number }>("/doctor/payouts/"),
        api<PublicReview[]>("/doctor/reviews/"),
      ]),
    [],
  );
  const { data } = useLoad(fetcher);
  if (!data) return null;
  const [bookings, payouts, reviews] = data;

  const now = new Date();
  const today = istDateKey(now);
  const weekAhead = new Date(now.getTime() + 7 * 24 * 3600 * 1000);
  const upcoming = bookings
    .filter((b) => b.status === "confirmed" && new Date(b.end_at) > now)
    .sort((a, b) => a.start_at.localeCompare(b.start_at));
  const todays = upcoming.filter((b) => istDateKey(b.start_at) === today);
  const thisWeek = upcoming.filter((b) => new Date(b.start_at) < weekAhead);
  const toMark = bookings.filter((b) => b.status === "confirmed" && new Date(b.end_at) <= now);
  const rated = reviews.filter((r) => r.rating);
  const average = rated.length ? rated.reduce((s, r) => s + r.rating, 0) / rated.length : null;
  const next = upcoming[0];

  return (
    <section aria-labelledby="overview" className="space-y-4">
      <h2 id="overview" className="sr-only">
        Overview
      </h2>
      <div className="rounded-3xl border border-teal-700/30 bg-teal-100/60 p-6">
        {next ? (
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
                Next session
              </p>
              <p className="mt-2 text-2xl font-semibold text-navy-900">
                {formatDateTime(next.start_at)}
              </p>
              <p className="mt-1 text-navy-800">
                {next.session_type === "video" ? "Video call" : "Chat"} with {next.client_name},
                until {formatTime(next.end_at)}
              </p>
            </div>
            <ButtonLink href={`/session/${next.id}`}>Open session and notes</ButtonLink>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-navy-800">No sessions booked yet. Open more times to be found.</p>
            <ButtonLink href="/doctor/availability" variant="secondary">
              Set availability
            </ButtonLink>
          </div>
        )}
      </div>
      <dl className="grid gap-3 sm:grid-cols-4">
        <Tile label="Today" value={String(todays.length)} href="/doctor/sessions">
          {todays.length === 1 ? "session" : "sessions"}
        </Tile>
        <Tile label="Next 7 days" value={String(thisWeek.length)} href="/doctor/calendar">
          {thisWeek.length === 1 ? "session" : "sessions"}
        </Tile>
        <Tile
          label="Rating"
          value={average === null ? "–" : average.toFixed(1)}
          href="/doctor/reviews"
        >
          {rated.length} {rated.length === 1 ? "review" : "reviews"}
        </Tile>
        <Tile label="To be released" value={rupees(payouts.on_hold_paise)} href="/doctor/earnings">
          after sessions end
        </Tile>
      </dl>
      {toMark.length > 0 && (
        <p className="text-sm text-navy-800">
          {toMark.length} finished {toMark.length === 1 ? "session needs" : "sessions need"}{" "}
          marking.{" "}
          <Link href="/doctor/sessions" className="font-semibold text-teal-800 underline">
            Go to sessions
          </Link>
        </p>
      )}
    </section>
  );
}

function Tile({
  label,
  value,
  href,
  children,
}: {
  label: string;
  value: string;
  href: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className="block rounded-2xl border border-line bg-white p-4 hover:border-teal-700/50"
    >
      <dt className="text-xs font-semibold uppercase tracking-wide text-navy-600">{label}</dt>
      <dd className="mt-1">
        <span className="text-2xl font-semibold text-navy-900">{value}</span>{" "}
        <span className="text-sm text-navy-600">{children}</span>
      </dd>
    </Link>
  );
}
