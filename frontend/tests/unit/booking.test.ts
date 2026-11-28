import { describe, expect, it } from "vitest";

import { splitBookings } from "@/app/client/bookings/booking-list";
import { checkoutOptions } from "@/lib/razorpay";
import type { ClientBooking } from "@/lib/types";

describe("Razorpay Checkout options", () => {
  const options = checkoutOptions(
    { key_id: "rzp_test_x", order_id: "order_1", amount: 60000, currency: "INR" },
    { onSuccess: () => {}, onDismiss: () => {} },
  );

  it("sends the order and nothing about the client, doctor or session", () => {
    expect(options).not.toHaveProperty("prefill");
    expect(options).not.toHaveProperty("notes");
    expect(options.description).toBe("Session booking");
    expect(options.name).toBe("MindCare");
    expect(options.order_id).toBe("order_1");
    expect(options.amount).toBe(60000);
  });
});

function booking(partial: Partial<ClientBooking>): ClientBooking {
  return {
    id: Math.random().toString(36),
    doctor: { id: "d", full_name: "Dr X", practitioner_type: "psychologist" },
    session_type: "video",
    start_at: "2030-01-07T04:30:00Z",
    end_at: "2030-01-07T05:20:00Z",
    status: "confirmed",
    fee_paise: 60000,
    cancellation_fee_paise: null,
    refund_paise: 0,
    hold_expires_at: null,
    checkout: null,
    review: null,
    can_review: false,
    created_at: "2030-01-01T00:00:00Z",
    ...partial,
  };
}

describe("splitBookings", () => {
  const now = new Date("2030-01-07T00:00:00Z");

  it("puts future confirmed and unpaid sessions in upcoming, soonest first", () => {
    const later = booking({ start_at: "2030-01-09T04:30:00Z", end_at: "2030-01-09T05:20:00Z" });
    const sooner = booking({});
    const unpaid = booking({
      status: "pending_payment",
      start_at: "2030-01-08T04:30:00Z",
      end_at: "2030-01-08T05:20:00Z",
    });
    const { upcoming } = splitBookings([later, sooner, unpaid], now);
    expect(upcoming.map((b) => b.id)).toEqual([sooner.id, unpaid.id, later.id]);
  });

  it("puts cancelled and finished sessions in past and hides lapsed unpaid holds", () => {
    const cancelled = booking({ status: "cancelled_client" });
    const done = booking({
      status: "completed",
      start_at: "2030-01-01T04:30:00Z",
      end_at: "2030-01-01T05:20:00Z",
    });
    const expired = booking({ status: "expired" });
    const { upcoming, past } = splitBookings([cancelled, done, expired], now);
    expect(upcoming).toEqual([]);
    expect(past.map((b) => b.id)).toEqual([cancelled.id, done.id]);
  });
});
