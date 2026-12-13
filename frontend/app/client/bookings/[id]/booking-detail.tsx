"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";

import { CrisisBanner } from "@/components/crisis";
import { ClientPrescriptions } from "@/components/prescriptions";
import { RequireRole } from "@/components/guard";
import { ReviewForm } from "@/components/review-form";
import { Button, ButtonLink, Card, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, rupees } from "@/lib/format";
import { BOOKING_STATUS_LABELS, PRACTITIONER_LABELS } from "@/lib/labels";
import { payWithRazorpay } from "@/lib/razorpay";
import type { ClientBooking } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

export function BookingDetail() {
  return <RequireRole roles={["client"]}>{() => <BookingDetailInner />}</RequireRole>;
}

function BookingDetailInner() {
  const { id } = useParams<{ id: string }>();
  const fetcher = useCallback(() => api<ClientBooking>(`/client/bookings/${id}/`), [id]);
  const {
    data: booking,
    error,
    reload: load,
    setData: setBooking,
  } = useLoad(fetcher, "We couldn't load this session.");

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!booking) return <Loading />;

  return (
    <div className="space-y-8">
      <Link href="/client/bookings" className="text-sm font-semibold text-teal-800 underline">
        All my sessions
      </Link>
      <PageTitle title={formatDateTime(booking.start_at)} />
      <CrisisBanner />
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-navy-900">
            {booking.session_type === "video" ? "Video" : "Chat"} session, 50 minutes
          </h2>
          <StatusPill tone={booking.status === "confirmed" ? "success" : "info"}>
            {BOOKING_STATUS_LABELS[booking.status]}
          </StatusPill>
        </div>
        <p className="text-navy-800">
          With {booking.doctor.full_name}, {PRACTITIONER_LABELS[booking.doctor.practitioner_type]}.{" "}
          <Link
            href={`/doctors/${booking.doctor.id}`}
            className="font-semibold text-teal-800 underline"
          >
            View profile
          </Link>
        </p>
        <StatusMessage booking={booking} />
        {booking.status === "confirmed" && (
          <ButtonLink href={`/session/${booking.id}`}>Go to session</ButtonLink>
        )}
        {booking.status === "cancelled_doctor" && (
          // Priority rebooking (PRD §5, decided 2026-11-29): the refund is automatic, and
          // this takes the client straight to the same doctor's open times.
          <div className="space-y-2">
            <ButtonLink href={`/doctors/${booking.doctor.id}?type=${booking.session_type}`}>
              Rebook with {booking.doctor.full_name}
            </ButtonLink>
            <p className="text-sm text-navy-600">
              Or{" "}
              <Link href="/doctors" className="font-semibold text-teal-800 underline">
                choose another doctor
              </Link>
              . Your refund for this session is already on its way.
            </p>
          </div>
        )}
      </Card>
      {(booking.status === "confirmed" || booking.status === "completed") && (
        <ClientPrescriptions bookingId={booking.id} />
      )}
      <ReviewForm
        bookingId={booking.id}
        existing={booking.review}
        canReview={booking.can_review}
        onSaved={(review) => setBooking({ ...booking, review, can_review: false })}
      />
      {booking.status === "pending_payment" && <PayNow booking={booking} onPaid={load} />}
      {(booking.status === "confirmed" || booking.status === "pending_payment") &&
        new Date(booking.start_at) > new Date() && (
          <CancelCard booking={booking} onCancelled={setBooking} />
        )}
    </div>
  );
}

function StatusMessage({ booking }: { booking: ClientBooking }) {
  const refund = booking.refund_paise;
  switch (booking.status) {
    case "confirmed":
      return (
        <Notice tone="success">
          You&apos;re booked. Fee paid: {rupees(booking.fee_paise)}. The session will open here a
          few minutes before it starts.
        </Notice>
      );
    case "pending_payment":
      return <Notice>This time is held for you while you pay. It isn&apos;t booked yet.</Notice>;
    case "cancelled_client":
    case "cancelled_doctor":
    case "no_show_client":
      return (
        <Notice>
          {booking.status === "cancelled_doctor" ? "Your doctor had to cancel. We're sorry. " : ""}
          {refund > 0
            ? `A refund of ${rupees(refund)} is on its way to your original payment method. Banks usually take 5–7 working days.`
            : booking.cancellation_fee_paise
              ? `A fee of ${rupees(booking.cancellation_fee_paise)} applied.`
              : "No payment was taken."}
        </Notice>
      );
    case "expired":
      return (
        <Notice>
          {refund > 0
            ? `This time was taken before your payment arrived, so we've refunded ${rupees(refund)}.`
            : "This booking wasn't paid for, so the time was released."}
        </Notice>
      );
    default:
      return null;
  }
}

function PayNow({ booking, onPaid }: { booking: ClientBooking; onPaid: () => Promise<void> }) {
  const { busy, error, run, setError } = useSubmit();

  async function pay() {
    const checkout = booking.checkout;
    if (!checkout) {
      setError("This booking can't be paid any more. Please choose a time again.");
      return;
    }
    await run(async () => {
      const result = await payWithRazorpay(checkout);
      if (!result) return;
      await api(`/client/bookings/${booking.id}/pay/`, { method: "POST", body: result });
      await onPaid();
    });
  }

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Finish paying</h2>
      {error && <Notice tone="error">{error}</Notice>}
      <Button onClick={pay} busy={busy}>
        Pay {rupees(booking.fee_paise)}
      </Button>
    </Card>
  );
}

function CancelCard({
  booking,
  onCancelled,
}: {
  booking: ClientBooking;
  onCancelled: (b: ClientBooking) => void;
}) {
  const [quote, setQuote] = useState<{ fee_paise: number; refund_paise: number } | null>(null);
  const { busy, error, run } = useSubmit();

  async function ask() {
    await run(async () => setQuote(await api(`/client/bookings/${booking.id}/cancel-quote/`)));
  }

  async function confirm() {
    const updated = await run(() =>
      api<ClientBooking>(`/client/bookings/${booking.id}/cancel/`, { method: "POST" }),
    );
    if (updated) onCancelled(updated);
  }

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Need to cancel?</h2>
      {error && <Notice tone="error">{error}</Notice>}
      {!quote ? (
        <Button variant="secondary" onClick={ask} busy={busy}>
          Cancel this session
        </Button>
      ) : (
        <div className="space-y-3">
          <p className="text-navy-800">
            {booking.status === "pending_payment"
              ? "Nothing has been paid, so there's no fee."
              : quote.fee_paise === 0
                ? `It's free to cancel now. You'll get ${rupees(quote.refund_paise)} back.`
                : `Cancelling now costs ${rupees(quote.fee_paise)}. You'll get ${rupees(quote.refund_paise)} back.`}
          </p>
          <div className="flex gap-3">
            <Button variant="danger" onClick={confirm} busy={busy}>
              Yes, cancel
            </Button>
            <Button variant="quiet" onClick={() => setQuote(null)}>
              Keep my session
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}
