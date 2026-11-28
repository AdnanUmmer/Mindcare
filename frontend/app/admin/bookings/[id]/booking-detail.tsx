"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime, paiseToInput, rupees, toPaise } from "@/lib/format";
import { BOOKING_STATUS_LABELS_NEUTRAL, DOCTOR_CANCEL_REASONS } from "@/lib/labels";
import type { AdminBookingDetail } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function AdminBookingDetailPage() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const { id } = useParams<{ id: string }>();
  const [b, setB] = useState<AdminBookingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<AdminBookingDetail>(`/admin/bookings/${id}/`)
      .then(setB)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load."));
  }, [id]);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!b) return <Loading />;
  const ended = new Date(b.end_at) <= new Date();

  return (
    <div className="space-y-8">
      <Link href="/admin/bookings" className="text-sm font-semibold text-teal-800 underline">
        All sessions
      </Link>
      <PageTitle title={formatDateTime(b.start_at)} />
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-navy-900">Booking</h2>
          <StatusPill>{BOOKING_STATUS_LABELS_NEUTRAL[b.status]}</StatusPill>
        </div>
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <Item label="Doctor">
            <Link href={`/admin/doctors/${b.doctor_id}`} className="text-teal-800 underline">
              {b.doctor_name}
            </Link>
          </Item>
          <Item label="Client account">
            <span className="font-mono text-xs">{b.client_id}</span>
          </Item>
          <Item label="Type">{b.session_type === "video" ? "Video" : "Chat"}</Item>
          <Item label="Fee">{rupees(b.fee_paise)}</Item>
          <Item label="Commission">{b.commission_bps / 100}%</Item>
          <Item label="Fee charged on cancellation">
            {b.cancellation_fee_paise === null
              ? "Not applicable"
              : rupees(b.cancellation_fee_paise)}
          </Item>
          {b.cancel_reason_code && (
            <Item label="Doctor's reason">
              {DOCTOR_CANCEL_REASONS[b.cancel_reason_code] ?? b.cancel_reason_code}
            </Item>
          )}
          {b.fee_override_reason && <Item label="Override reason">{b.fee_override_reason}</Item>}
          {b.outcome_reason && <Item label="Outcome note">{b.outcome_reason}</Item>}
        </dl>
        {!b.settled_at && b.status !== "confirmed" && b.status !== "pending_payment" && (
          <Notice tone="warn">
            Refund or payout steps are still pending with Razorpay. They retry automatically.
          </Notice>
        )}
      </Card>

      {b.payments.map((p) => (
        <Card key={p.razorpay_order_id} className="space-y-3 text-sm">
          <h2 className="text-lg font-semibold text-navy-900">Payment</h2>
          <dl className="grid gap-3 sm:grid-cols-3">
            <Item label="Order">
              <span className="font-mono text-xs">{p.razorpay_order_id}</span>
            </Item>
            <Item label="Payment">
              <span className="font-mono text-xs">{p.razorpay_payment_id ?? "None yet"}</span>
            </Item>
            <Item label="Status">{p.status}</Item>
          </dl>
          {p.refunds.length > 0 && (
            <ul className="space-y-1">
              {p.refunds.map((r) => (
                <li key={r.razorpay_refund_id}>
                  Refund {rupees(r.amount_paise)} ({r.reason_code}, {r.status}) on{" "}
                  {formatDateTime(r.created_at)}
                </li>
              ))}
            </ul>
          )}
          {p.transfer && (
            <p>
              Doctor&apos;s share {rupees(p.transfer.amount_paise)}
              {p.transfer.reversed_paise > 0 && `, ${rupees(p.transfer.reversed_paise)} taken back`}
              {p.transfer.on_hold ? ", on hold" : ", released"}.
            </p>
          )}
        </Card>
      ))}

      {(b.status === "cancelled_client" || b.status === "no_show_client") &&
        b.cancellation_fee_paise !== null &&
        b.cancellation_fee_paise > 0 && <FeeOverride booking={b} onDone={setB} />}
      {b.status === "confirmed" && ended && <Outcome booking={b} onDone={setB} />}
    </div>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="font-semibold text-navy-800">{label}</dt>
      <dd className="text-navy-800">{children}</dd>
    </div>
  );
}

function FeeOverride({
  booking,
  onDone,
}: {
  booking: AdminBookingDetail;
  onDone: (b: AdminBookingDetail) => void;
}) {
  const [fee, setFee] = useState(paiseToInput(booking.cancellation_fee_paise));
  const [reason, setReason] = useState("");
  const { busy, error, fields, run } = useSubmit();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const paise = toPaise(fee);
    const updated = await run(async () => {
      if (paise === null || Number.isNaN(paise)) {
        throw new ApiError(400, "Enter the new fee in rupees.", {
          fee_paise: ["Enter an amount in rupees."],
        });
      }
      return api<AdminBookingDetail>(`/admin/bookings/${booking.id}/fee-override/`, {
        method: "POST",
        body: { fee_paise: paise, reason },
      });
    });
    if (updated) onDone(updated);
  }

  return (
    <Card>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <h2 className="text-lg font-semibold text-navy-900">Lower the fee</h2>
        <p className="text-sm text-navy-600">
          The difference is refunded to the client and taken back from the doctor&apos;s share. This
          can&apos;t be undone.
        </p>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="New fee (₹)" errors={fields.fee_paise}>
            {(p) => (
              <input
                {...p}
                inputMode="decimal"
                value={fee}
                onChange={(e) => setFee(e.target.value)}
              />
            )}
          </Field>
          <Field
            label="Reason"
            hint="Kept on this booking only. Don't include anything about the client's health."
            errors={fields.reason}
          >
            {(p) => <input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
          </Field>
        </div>
        <Button type="submit" busy={busy} disabled={!reason.trim()}>
          Lower fee and refund
        </Button>
      </form>
    </Card>
  );
}

function Outcome({
  booking,
  onDone,
}: {
  booking: AdminBookingDetail;
  onDone: (b: AdminBookingDetail) => void;
}) {
  const [reason, setReason] = useState("");
  const { busy, error, fields, run } = useSubmit();

  async function mark(outcome: "completed" | "no_show_client") {
    const updated = await run(() =>
      api<AdminBookingDetail>(`/admin/bookings/${booking.id}/outcome/`, {
        method: "POST",
        body: { outcome, reason },
      }),
    );
    if (updated) onDone(updated);
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold text-navy-900">
        The doctor hasn&apos;t marked this yet
      </h2>
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="Reason" errors={fields.reason}>
        {(p) => <input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
      </Field>
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => mark("completed")} busy={busy} disabled={!reason.trim()}>
          Mark completed
        </Button>
        <Button
          variant="secondary"
          onClick={() => mark("no_show_client")}
          busy={busy}
          disabled={!reason.trim()}
        >
          Client didn&apos;t join
        </Button>
      </div>
    </Card>
  );
}
