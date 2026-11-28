"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, ApiError } from "@/lib/api";
import { formatDateTime, rupees } from "@/lib/format";
import { payWithRazorpay } from "@/lib/razorpay";
import type { Checkout, ClientBooking, PublicDoctor, SessionType } from "@/lib/types";

import { Button, Card, Notice } from "./ui";

/** Confirm a chosen time, then pay through Razorpay Checkout. */
export function BookPanel({
  doctor,
  sessionType,
  startAt,
  onCancel,
  onTaken,
}: {
  doctor: PublicDoctor;
  sessionType: SessionType;
  startAt: string;
  onCancel: () => void;
  onTaken: () => void;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [held, setHeld] = useState<string | null>(null);
  const fee = sessionType === "video" ? doctor.fee_video_paise : doctor.fee_chat_paise;

  async function payFor(bookingId: string, checkout: Checkout) {
    let result;
    try {
      result = await payWithRazorpay(checkout);
    } catch {
      setError("We couldn't open the payment window. Check your connection and try again.");
      setHeld(bookingId);
      return;
    }
    if (!result) {
      // Closed without paying. The time stays held for a short while.
      setHeld(bookingId);
      return;
    }
    try {
      await api<ClientBooking>(`/client/bookings/${bookingId}/pay/`, {
        method: "POST",
        body: result,
      });
    } catch (err) {
      // 409: paid too late and the time was taken (refund started). 503: still checking.
      // Either way the booking page explains what happens next.
      if (!(err instanceof ApiError) || ![409, 503].includes(err.status)) {
        setError(err instanceof ApiError ? err.message : "Something went wrong.");
        return;
      }
    }
    router.push(`/client/bookings/${bookingId}`);
  }

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ booking: ClientBooking; checkout: Checkout }>("/client/bookings/", {
        method: "POST",
        body: { doctor: doctor.id, session_type: sessionType, start_at: startAt },
      });
      await payFor(res.booking.id, res.checkout);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        onTaken();
      }
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="space-y-4 border-teal-700/40">
      <h3 className="text-lg font-semibold text-navy-900">Book this session</h3>
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="font-semibold text-navy-800">When (India time)</dt>
          <dd className="text-navy-800">{formatDateTime(startAt)}, 50 minutes</dd>
        </div>
        <div>
          <dt className="font-semibold text-navy-800">Type</dt>
          <dd className="text-navy-800">{sessionType === "video" ? "Video" : "Chat"}</dd>
        </div>
        <div>
          <dt className="font-semibold text-navy-800">Fee</dt>
          <dd className="text-navy-800">{rupees(fee)}</dd>
        </div>
      </dl>
      <p className="text-sm text-navy-600">
        Free to cancel more than 24 hours before. Cancelling 1 to 24 hours before costs half the
        fee, and less than an hour before costs the full fee. If your doctor cancels, you get a full
        refund.
      </p>
      {error && <Notice tone="error">{error}</Notice>}
      {held && !error && (
        <Notice>
          We&apos;re holding this time for you for a few minutes. You can pay from{" "}
          <a className="font-semibold underline" href={`/client/bookings/${held}`}>
            your bookings
          </a>
          .
        </Notice>
      )}
      <div className="flex flex-wrap gap-3">
        <Button onClick={start} busy={busy} disabled={Boolean(held)}>
          Pay {rupees(fee)}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Choose another time
        </Button>
      </div>
      <p className="text-xs text-navy-600">
        Payment is handled by Razorpay. MindCare never sees your card or UPI details.
      </p>
    </Card>
  );
}
