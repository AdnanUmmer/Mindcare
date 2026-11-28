import { createHmac } from "node:crypto";

import { expect, type Page } from "@playwright/test";

/** RFC 6238 TOTP, as an authenticator app would compute it. */
export function totp(base32Secret: string, at: number = Date.now()): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const ch of base32Secret.replace(/=+$/, "").toUpperCase()) {
    bits += alphabet.indexOf(ch).toString(2).padStart(5, "0");
  }
  const bytes = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 1000 / 30)));
  const hmac = createHmac("sha1", bytes).update(counter).digest();
  const offset = hmac[hmac.length - 1]! & 0x0f;
  const code = (hmac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return code.toString().padStart(6, "0");
}

/** A fresh TOTP code that won't be one the server has already accepted in this window. */
export async function freshTotp(secret: string, used: Set<string>): Promise<string> {
  for (;;) {
    const code = totp(secret);
    if (!used.has(code)) {
      used.add(code);
      return code;
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
}

/** Go through the MFA setup screen; returns the TOTP secret. */
export async function enrolMfa(page: Page, used: Set<string>): Promise<string> {
  await expect(page).toHaveURL(/\/mfa\/setup/);
  await page.getByRole("button", { name: "Start" }).click();
  await page.getByText("Can't scan? Enter this key instead").click();
  const secret = (await page.locator("details code").textContent())!.trim();
  await page.getByLabel("6-digit code").fill(await freshTotp(secret, used));
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByRole("heading", { name: "Save your backup codes" })).toBeVisible();
  await page.getByRole("button", { name: /saved them/ }).click();
  return secret;
}

export async function logIn(page: Page, identifier: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email or mobile number").fill(identifier);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
}

export async function logOut(page: Page) {
  await page.getByRole("button", { name: "Log out" }).click();
  // Logging out lands on the public home page, signed out.
  await expect(page).toHaveURL(/\/$/);
  await expect(
    page.getByRole("banner").getByRole("link", { name: "Log in", exact: true }),
  ).toBeVisible();
}

// Tiny but valid file headers: the backend checks magic bytes, not extensions.
export const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
export const PNG = Buffer.from(
  "89504e470d0a1a0a0000000d4948445200000001000000010806000000" +
    "1f15c4890000000d49444154789c6360000000000200015e2c2e6b0000000049454e44ae426082",
  "hex",
);

// Must match backend/tests/e2e_server.py. The API server uses a fake Razorpay.
const E2E_RAZORPAY_SECRET = "e2e-razorpay-secret-not-real";

/**
 * Replace Razorpay's Checkout script with a stub that "pays" immediately, signing the
 * result like Razorpay does. The real API still verifies the signature and the payment.
 */
export async function stubRazorpayCheckout(page: Page) {
  await page.exposeFunction("__e2ePay", (orderId: string) => {
    const paymentId = orderId.replace(/^order_/, "pay_");
    return {
      razorpay_order_id: orderId,
      razorpay_payment_id: paymentId,
      razorpay_signature: createHmac("sha256", E2E_RAZORPAY_SECRET)
        .update(`${orderId}|${paymentId}`)
        .digest("hex"),
    };
  });
  await page.route("https://checkout.razorpay.com/v1/checkout.js", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `window.Razorpay = function (options) {
        this.on = function () {};
        this.open = function () {
          window.__e2ePay(options.order_id).then(function (r) { options.handler(r); });
        };
      };`,
    }),
  );
}

/** Razorpay's checkout signature for the fake payment of `orderId`. */
export function signCheckout(orderId: string) {
  const paymentId = orderId.replace(/^order_/, "pay_");
  return {
    razorpay_order_id: orderId,
    razorpay_payment_id: paymentId,
    razorpay_signature: createHmac("sha256", E2E_RAZORPAY_SECRET)
      .update(`${orderId}|${paymentId}`)
      .digest("hex"),
  };
}

/** Call the API as the page's signed-in user, sending the CSRF token like the app does. */
export async function apiCall(
  page: Page,
  method: "get" | "post" | "patch",
  path: string,
  data?: unknown,
) {
  if (method === "get") return page.request.get(path);
  const cookie = async () =>
    (await page.context().cookies()).find((c) => c.name === "csrftoken")?.value;
  let token = await cookie();
  if (!token) {
    await page.request.get("/api/v1/auth/csrf/");
    token = await cookie();
  }
  return page.request[method](path, { data, headers: { "X-CSRFToken": token ?? "" } });
}
