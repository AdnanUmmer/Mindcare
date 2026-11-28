"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, rupees } from "@/lib/format";
import { BOOKING_STATUS_LABELS_DOCTOR, DOCTOR_CANCEL_REASONS } from "@/lib/labels";
import type { DoctorBooking } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function Sessions() {
  return <RequireRole roles={["doctor"]}>{() => <SessionsInner />}</RequireRole>;
}

function SessionsInner() {
  const [items, setItems] = useState<DoctorBooking[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await api<DoctorBooking[]>("/doctor/bookings/"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load sessions.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!items) return <Loading />;
  const now = new Date();
  const toMark = items.filter((b) => b.status === "confirmed" && new Date(b.end_at) <= now);
  const upcoming = items.filter((b) => b.status === "confirmed" && new Date(b.end_at) > now);
  const past = items.filter((b) => b.status !== "confirmed").reverse();

  return (
    <div className="space-y-8">
      <PageTitle
        title="Sessions"
        intro="Times are in India time. Clients are shown by the name they chose; their contact details stay private."
      />
      {toMark.length > 0 && (
        <Section title="Please mark these">
          <Notice>
            Sessions you don&apos;t mark are counted as completed 24 hours after they end.
          </Notice>
          {toMark.map((b) => (
            <Row key={b.id} booking={b} onChange={load} />
          ))}
        </Section>
      )}
      <Section title="Upcoming">
        {upcoming.length === 0 ? (
          <li className="text-navy-600">No upcoming sessions.</li>
        ) : (
          upcoming.map((b) => <Row key={b.id} booking={b} onChange={load} />)
        )}
      </Section>
      {past.length > 0 && (
        <Section title="Past">
          {past.map((b) => (
            <Row key={b.id} booking={b} onChange={load} />
          ))}
        </Section>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">{title}</h2>
      <ul className="space-y-3">{children}</ul>
    </section>
  );
}

function Row({ booking, onChange }: { booking: DoctorBooking; onChange: () => Promise<void> }) {
  const { busy, error, run } = useSubmit();
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("unwell");
  const ended = new Date(booking.end_at) <= new Date();
  const started = new Date(booking.start_at) <= new Date();
  const label = `${formatDateTime(booking.start_at)} with ${booking.client_name}`;

  async function act(path: string, body?: unknown) {
    const ok = await run(() =>
      api(`/doctor/bookings/${booking.id}/${path}/`, { method: "POST", body }),
    );
    if (ok !== undefined) await onChange();
  }

  return (
    <li className="space-y-3 rounded-2xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-semibold text-navy-800">{formatDateTime(booking.start_at)}</p>
          <p className="text-sm text-navy-600">
            {booking.session_type === "video" ? "Video" : "Chat"} with {booking.client_name} ·{" "}
            {rupees(booking.fee_paise)}
          </p>
        </div>
        <StatusPill tone={booking.status === "completed" ? "success" : "info"}>
          {BOOKING_STATUS_LABELS_DOCTOR[booking.status]}
        </StatusPill>
      </div>
      {booking.status !== "cancelled_client" && booking.status !== "cancelled_doctor" && (
        <Link
          href={`/session/${booking.id}`}
          className="text-sm font-semibold text-teal-800 underline"
        >
          {booking.status === "confirmed" ? "Open session and notes" : "Notes and chat"}
          <span className="sr-only"> for {label}</span>
        </Link>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {booking.status === "confirmed" && ended && (
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => act("complete")} busy={busy}>
            Mark completed<span className="sr-only"> for {label}</span>
          </Button>
          <Button variant="secondary" onClick={() => act("no-show")} busy={busy}>
            Client didn&apos;t join<span className="sr-only"> for {label}</span>
          </Button>
        </div>
      )}
      {booking.status === "confirmed" &&
        !started &&
        (cancelling ? (
          <div className="space-y-3 rounded-xl bg-offwhite p-4">
            <p className="text-sm text-navy-800">
              The client gets a full refund and is told you had to cancel.
            </p>
            <Field label="Reason">
              {(p) => (
                <select {...p} value={reason} onChange={(e) => setReason(e.target.value)}>
                  {Object.entries(DOCTOR_CANCEL_REASONS).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <div className="flex gap-3">
              <Button
                variant="danger"
                busy={busy}
                onClick={() => act("cancel", { reason_code: reason })}
              >
                Cancel session
              </Button>
              <Button variant="quiet" onClick={() => setCancelling(false)}>
                Keep it
              </Button>
            </div>
          </div>
        ) : (
          <Button variant="quiet" onClick={() => setCancelling(true)}>
            I need to cancel<span className="sr-only"> {label}</span>
          </Button>
        ))}
    </li>
  );
}
