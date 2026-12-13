/**
 * Razorpay Checkout in the browser. MindCare sends only the order: no name, email,
 * phone, doctor or session details are passed to Razorpay (CLAUDE.md rule 1).
 * The client types their payment details into Razorpay's own window.
 */
import type { Checkout } from "./types";

export const CHECKOUT_SRC = "https://checkout.razorpay.com/v1/checkout.js";

export interface RazorpaySuccess {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

interface RazorpayInstance {
  open: () => void;
  on: (event: string, cb: () => void) => void;
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayInstance;
  }
}

let loading: Promise<void> | null = null;

export function loadCheckout(): Promise<void> {
  if (typeof window !== "undefined" && window.Razorpay) return Promise.resolve();
  loading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = CHECKOUT_SRC;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      loading = null;
      reject(new Error("checkout-unavailable"));
    };
    document.head.appendChild(script);
  });
  return loading;
}

/** Options passed to Razorpay. Exported so tests can check nothing personal is sent. */
export function checkoutOptions(
  checkout: Checkout,
  handlers: { onSuccess: (r: RazorpaySuccess) => void; onDismiss: () => void },
): Record<string, unknown> {
  return {
    key: checkout.key_id,
    order_id: checkout.order_id,
    amount: checkout.amount,
    currency: checkout.currency,
    name: "MindCare",
    description: "Session booking",
    theme: { color: "#0e7c7b" },
    handler: handlers.onSuccess,
    modal: { ondismiss: handlers.onDismiss, confirm_close: false },
  };
}

/** What a demo site sends instead of a Razorpay payment (see backend demo_gateway.py). */
export function demoPayment(checkout: Checkout): RazorpaySuccess {
  return {
    razorpay_order_id: checkout.order_id,
    razorpay_payment_id: checkout.order_id.replace(/^order_demo/, "pay_demo"),
    razorpay_signature: "0".repeat(64),
  };
}

/** Open Checkout. Resolves with Razorpay's response, or null if the client closed it. */
export async function payWithRazorpay(checkout: Checkout): Promise<RazorpaySuccess | null> {
  if (checkout.demo) return demoPayment(checkout);
  await loadCheckout();
  const Razorpay = window.Razorpay;
  if (!Razorpay) throw new Error("checkout-unavailable");
  return new Promise((resolve) => {
    const rzp = new Razorpay(
      checkoutOptions(checkout, { onSuccess: resolve, onDismiss: () => resolve(null) }),
    );
    rzp.on("payment.failed", () => {
      /* Razorpay shows its own retry screen; the client can try again or close it. */
    });
    rzp.open();
  });
}
