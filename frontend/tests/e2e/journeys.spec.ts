/**
 * End-to-end journeys against the real Django API (fresh database each run).
 * Doctor signs up and submits credentials → admin verifies → doctor sets hours →
 * client finds them by language. Permission boundaries are checked along the way.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import {
  apiCall,
  enrolMfa,
  freshTotp,
  logIn,
  logOut,
  PDF,
  PNG,
  signCheckout,
  stubRazorpayCheckout,
} from "./helpers";

const DOCTOR = {
  name: "Dr Meera Nair",
  email: "meera@e2e.test",
  phone: "9000000002",
  password: "e2e doctor password",
};
const CLIENT = {
  name: "Asha K",
  email: "asha@e2e.test",
  phone: "9000000003",
  password: "e2e client password",
};
const ADMIN = { email: "admin@e2e.test", password: "e2e admin password" };

test.describe.configure({ mode: "serial" });

const used = new Set<string>();
let doctorSecret = "";
let adminSecret = "";

test("signed-out visitors are sent to login from private pages", async ({ page }) => {
  for (const path of ["/doctor", "/admin/doctors", "/client/bookings"]) {
    await page.goto(path);
    await expect(page).toHaveURL(new RegExp(`/login\\?next=${encodeURIComponent(path)}`));
  }
  // And the API itself refuses them, whatever the UI does.
  const res = await page.request.get("/api/v1/admin/doctors/");
  expect(res.status()).toBe(403);
});

test("a doctor signs up, sets up MFA and submits credentials", async ({ page }) => {
  await page.goto("/register/doctor");
  await page.getByLabel("I am a").selectOption("psychologist");
  await page.getByLabel("Full name").fill(DOCTOR.name);
  await page.getByLabel("Email").fill(DOCTOR.email);
  await page.getByLabel("Mobile number").fill(DOCTOR.phone);
  await page.getByLabel("Password").fill(DOCTOR.password);
  await page.getByLabel(/terms of use/).check();
  await page.getByLabel(/privacy policy/).check();
  await page.getByRole("button", { name: "Create account" }).click();

  // MFA is mandatory for doctors: nothing else is reachable first.
  doctorSecret = await enrolMfa(page, used);
  await expect(page).toHaveURL(/\/doctor$/);
  await expect(page.getByText("Not submitted yet")).toBeVisible();

  // Submitting too early lists what's missing.
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("Still needed")).toBeVisible();
  await expect(page.getByText("Your registration number")).toBeVisible();

  await page.getByLabel("Highest qualification").fill("M.Phil Clinical Psychology");
  await page.getByLabel("Registration body").selectOption("rci");
  await page.getByLabel("Registration number").fill("A12345");
  await page
    .getByRole("group", { name: "Languages you can hold sessions in" })
    .getByText("Hindi", { exact: true })
    .click();
  await page.getByRole("group", { name: "Specialties" }).getByText("Anxiety and stress").click();
  await page.getByLabel("Video session fee (₹, 50 minutes)").fill("100");
  await page.getByLabel("About you").fill("I work gently and at your pace.");
  await page.getByRole("button", { name: "Save details" }).click();
  // ₹100 is below the admin-set floor.
  await expect(page.getByText(/Fee must be between ₹399 and ₹2,000/)).toBeVisible();
  await page.getByLabel("Video session fee (₹, 50 minutes)").fill("699");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  const uploads: [string, Buffer, string][] = [
    ["Degree certificate", PDF, "degree.pdf"],
    ["Registration certificate", PDF, "rci.pdf"],
    ["Government ID", PNG, "id.png"],
    ["Profile photo", PNG, "photo.png"],
  ];
  for (const [label, content, name] of uploads) {
    const row = page.locator("li", { hasText: label });
    await row.locator('input[type="file"]').setInputFiles({
      name,
      mimeType: name.endsWith(".pdf") ? "application/pdf" : "image/png",
      buffer: content,
    });
    await expect(row.getByText(/^Uploaded /)).toBeVisible();
  }

  // A file that isn't really a PDF or image is refused.
  const degree = page.locator("li", { hasText: "Degree certificate" });
  await degree.locator('input[type="file"]').setInputFiles({
    name: "fake.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("not really a pdf"),
  });
  await expect(degree.getByText("Please upload a PDF, JPEG or PNG.")).toBeVisible();

  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("Waiting for review", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Highest qualification")).toBeDisabled();
  await logOut(page);
});

test("an admin enrols MFA, reviews documents and approves the doctor", async ({ page }) => {
  await logIn(page, ADMIN.email, ADMIN.password);
  adminSecret = await enrolMfa(page, used);
  await expect(page).toHaveURL(/\/admin\/doctors$/);

  await page.getByRole("link", { name: DOCTOR.name }).click();
  await expect(page.getByRole("heading", { name: DOCTOR.name })).toBeVisible();
  // exact: the queue page stays mounted (hidden) after navigating, with this number in it.
  await expect(page.getByText("A12345", { exact: true })).toBeVisible();
  // Verification screens never show the doctor's contact details.
  await expect(page.getByText(DOCTOR.email)).toHaveCount(0);
  await expect(page.getByText(DOCTOR.phone)).toHaveCount(0);

  const href = await page
    .getByRole("link", { name: /Open.*Degree certificate/ })
    .getAttribute("href");
  const file = await page.request.get(href!);
  expect(file.status()).toBe(200);
  expect((await file.body()).subarray(0, 5).toString()).toBe("%PDF-");

  // Rejecting needs a reason; cancel and approve instead.
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByRole("button", { name: "Confirm: reject" })).toBeDisabled();
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("button", { name: "Confirm: approve" }).click();
  await expect(page.getByText("Approved").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Suspend" })).toBeVisible();

  // Bookings open once the doctor's Razorpay linked account is recorded.
  const account = page.getByLabel("Razorpay linked account ID");
  await account.fill("bank details");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText(/Enter a Razorpay linked account ID/)).toBeVisible();
  await account.fill("acc_E2ELINKED00001");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  // The approval is in the audit log, without personal details.
  await page.getByRole("link", { name: "Audit log" }).click();
  await expect(page.getByRole("cell", { name: "doctor.approve" })).toBeVisible();
  await expect(page.getByText(DOCTOR.email)).toHaveCount(0);
  await logOut(page);
});

test("the approved doctor sets weekly hours and can't open client pages", async ({ page }) => {
  await logIn(page, DOCTOR.email, DOCTOR.password);
  await expect(page).toHaveURL(/\/mfa\/verify/);
  await page.getByLabel("6-digit code").fill(await freshTotp(doctorSecret, used));
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/doctor$/);
  await expect(page.getByText("You're verified.")).toBeVisible();

  await page.getByRole("link", { name: "Availability" }).click();
  // Two days ahead, so a 10:00 session is always more than 24 hours away (free to cancel).
  const sessionDay = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    timeZone: "Asia/Kolkata",
  }).format(new Date(Date.now() + 2 * 24 * 3600 * 1000));
  await page.getByLabel("Day", { exact: true }).selectOption({ label: sessionDay });
  await page.getByLabel("From").first().fill("10:00");
  await page.getByLabel("Until").first().fill("13:00");
  await page.getByRole("button", { name: "Add window" }).click();
  await expect(
    page.getByRole("button", { name: `Remove ${sessionDay}, 10:00 to 13:00` }),
  ).toBeVisible();

  // The doctor directory is public, but only clients can book.
  await page.goto("/client/search");
  await expect(page).toHaveURL(/\/doctors$/);
  const api = await page.request.post("/api/v1/client/bookings/", {
    data: {},
    headers: {
      "X-CSRFToken": (await page.context().cookies()).find((c) => c.name === "csrftoken")!.value,
    },
  });
  expect(api.status()).toBe(403);
  await logOut(page);
});

test("a client finds the doctor by language and sees open times", async ({ page }) => {
  await page.goto("/register/client");
  await page.getByLabel("Full name").fill(CLIENT.name);
  await page.getByLabel("Email").fill(CLIENT.email);
  await page.getByLabel("Mobile number").fill(CLIENT.phone);
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByLabel("Sex").selectOption("female");
  await page.getByLabel("Password").fill(CLIENT.password);
  await page.getByLabel(/terms of use/).check();
  await page.getByLabel(/privacy policy/).check();
  await page.getByRole("button", { name: "Create account" }).click();

  // MFA is optional for clients: straight to the doctor list.
  await expect(page).toHaveURL(/\/doctors$/);
  await expect(page.getByRole("heading", { name: "Need help right now?" })).toBeVisible();

  // Nobody speaks Tamil yet: clear message and an offer to be told. Filters apply on click.
  const languages = page.getByRole("group", { name: "Session language" });
  await languages.getByRole("button", { name: "Tamil", exact: true }).click();
  await expect(page.getByText(/don't have doctors who speak Tamil yet/)).toBeVisible();
  await page.getByRole("button", { name: "Let me know when one joins" }).click();
  await expect(page.getByText("We'll let you know when one joins.")).toBeVisible();

  // Hindi matches. Search filters go in the request body, never the URL.
  await languages.getByRole("button", { name: "Tamil", exact: true }).click();
  const [request] = await Promise.all([
    page.waitForRequest((r) => r.url().includes("/doctors/search/")),
    languages.getByRole("button", { name: "Hindi", exact: true }).click(),
  ]);
  expect(request.method()).toBe("POST");
  expect(request.url()).not.toContain("hi");
  expect(page.url()).not.toContain("hi");
  await expect(page.getByRole("link", { name: DOCTOR.name, exact: true })).toBeVisible();
  await expect(page.getByText("₹699", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: DOCTOR.name, exact: true }).click();
  await expect(page.getByRole("heading", { name: DOCTOR.name })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Need help right now?" })).toBeVisible();
  await expect(page.getByText("Choose a time (India time)")).toBeVisible();
  await expect(page.getByText(/10:00\s*am/i).first()).toBeVisible();
  // The client never sees the doctor's contact details.
  const html = await page.content();
  expect(html).not.toContain(DOCTOR.email);
  expect(html).not.toContain(DOCTOR.phone);

  await page.getByRole("button", { name: "Make this my doctor" }).click();
  await expect(page.getByRole("button", { name: "My doctor", pressed: true })).toBeVisible();

  // Clients can't reach admin or doctor screens, or their APIs.
  await page.goto("/admin/doctors");
  await expect(page).toHaveURL(/\/doctors$/);
  expect((await page.request.get("/api/v1/admin/doctors/")).status()).toBe(403);
  expect((await page.request.get("/api/v1/doctor/profile/")).status()).toBe(403);
});

test("a visitor browses, picks a time, signs up and lands back on that time", async ({ page }) => {
  // No account: the home page leads straight into the doctor list.
  await page.goto("/");
  await page.getByRole("button", { name: "Find my doctor" }).click();
  await expect(page).toHaveURL(/\/doctors$/);
  await page.getByRole("link", { name: DOCTOR.name, exact: true }).click();
  await expect(page.getByText(DOCTOR.email)).toHaveCount(0);

  const slot = page.getByRole("button", { name: /12:00\s*pm/i }).first();
  const when = (await slot.getAttribute("aria-label"))!;
  await slot.click();
  await expect(slot).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: /Book for ₹699/ }).click();
  await expect(page.getByText(/Create a free account to confirm this time/)).toBeVisible();
  await page.getByRole("link", { name: "Create account and continue" }).click();

  await page.getByLabel("Full name").fill("Ravi V");
  await page.getByLabel("Email").fill("ravi@e2e.test");
  await page.getByLabel("Mobile number").fill("9000000004");
  await page.getByLabel("Date of birth").fill("1992-02-02");
  await page.getByLabel("Sex").selectOption("female");
  await page.getByLabel("Password").fill("e2e visitor password");
  await page.getByLabel(/terms of use/).check();
  await page.getByLabel(/privacy policy/).check();
  await page.getByRole("button", { name: "Create account" }).click();

  // Straight back to the same doctor and time, ready to pay.
  await expect(page).toHaveURL(/\/doctors\/[0-9a-f-]{36}\?type=video&at=/);
  await expect(page.getByRole("heading", { name: "Check and pay" })).toBeVisible();
  await expect(page.getByText(`${when} (India time)`)).toBeVisible();
  await expect(page.getByRole("button", { name: /Pay ₹699/ })).toBeVisible();
  await logOut(page);
});

async function openDoctorProfile(page: import("@playwright/test").Page) {
  await page.goto("/doctors");
  await page.getByRole("link", { name: DOCTOR.name, exact: true }).click();
  await expect(page.getByRole("heading", { name: DOCTOR.name })).toBeVisible();
}

test("legal and contact pages are reachable, and a client manages their account", async ({
  page,
}) => {
  // Razorpay checks for these pages before activating live payments.
  await page.goto("/");
  const footer = page.getByRole("contentinfo");
  for (const [link, heading] of [
    ["Terms of use", "Terms of use"],
    ["Privacy policy", "Privacy policy"],
    ["Cancellations and refunds", "Cancellations and refunds"],
    ["Contact us", "Contact us"],
  ]) {
    await footer.getByRole("link", { name: link, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "Grievance officer" })).toBeVisible();

  // Forgot password never says whether an account exists.
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();
  // Cache Components keeps the login page mounted (hidden), so pick the visible field.
  await page.getByLabel("Email or mobile number").filter({ visible: true }).fill("nobody@e2e.test");
  await page.getByRole("button", { name: "Email me a reset link" }).click();
  await expect(page.getByText(/If that matches an account/)).toBeVisible();

  await logIn(page, CLIENT.email, CLIENT.password);
  await expect(page).toHaveURL(/\/doctors$/);
  await page.goto("/account");
  await page.getByLabel("Name your doctor sees").fill("Ashu");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Name your doctor sees")).toHaveValue("Ashu");
  // Blank means "show my full name" (as at sign-up), which later journeys rely on.
  await page.getByLabel("Name your doctor sees").fill("");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByLabel("Name your doctor sees")).toHaveValue(CLIENT.name);
  await expect(page.getByText("Not confirmed")).toBeVisible();

  // Age and sex are needed on prescriptions and can be changed here.
  await page.getByLabel("Sex").selectOption("other");
  await page.getByRole("button", { name: "Save age and sex" }).click();
  await page.reload();
  await expect(page.getByLabel("Sex")).toHaveValue("other");

  await page.getByLabel("Current password").fill("not my password");
  await page.getByLabel("New password", { exact: true }).fill("a brand new passphrase");
  await page.getByLabel("Type the new password again").fill("a brand new passphrase");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("That isn't your current password.")).toBeVisible();

  await page.getByLabel("Current password").fill(CLIENT.password);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText(/Your password is changed/)).toBeVisible();
  CLIENT.password = "a brand new passphrase"; // later journeys log in with the new one
  await logOut(page);
});

test("a client books and pays, then cancels free of charge", async ({ page }) => {
  await stubRazorpayCheckout(page);
  await logIn(page, CLIENT.email, CLIENT.password);
  await expect(page).toHaveURL(/\/doctors$/);

  await openDoctorProfile(page);
  await page
    .getByRole("button", { name: /10:00\s*am/i })
    .first()
    .click();
  await page.getByRole("button", { name: /Book for ₹699/ }).click();
  await expect(page.getByRole("heading", { name: "Check and pay" })).toBeVisible();
  await expect(page.getByText(/Free to cancel more than 24 hours before/)).toBeVisible();
  await page.getByRole("button", { name: /Pay ₹699/ }).click();

  // Paid through (stubbed) Razorpay Checkout, verified by the real API.
  await expect(page).toHaveURL(/\/client\/bookings\/[0-9a-f-]{36}$/);
  await expect(page.getByText(/You're booked/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Need help right now?" })).toBeVisible();

  // The slot is shown as booked (greyed out, not clickable) for everyone else.
  await openDoctorProfile(page);
  await expect(page.getByRole("button", { name: /10:00\s*am$/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /10:00\s*am, booked/i })).toBeDisabled();

  await page.getByRole("link", { name: "My sessions" }).click();
  await expect(page.getByText("Your next session")).toBeVisible();
  await page.getByRole("link", { name: "Details" }).click();
  await page.getByRole("button", { name: "Cancel this session" }).click();
  await expect(page.getByText("It's free to cancel now. You'll get ₹699 back.")).toBeVisible();
  await page.getByRole("button", { name: "Yes, cancel" }).click();
  await expect(page.getByText(/A refund of ₹699 is on its way/)).toBeVisible();
  await expect(page.getByText("Cancelled by you")).toBeVisible();

  // Book 11:00 for the doctor's journey below.
  await openDoctorProfile(page);
  await page
    .getByRole("button", { name: /11:00\s*am/i })
    .first()
    .click();
  await page.getByRole("button", { name: /Book for ₹699/ }).click();
  await page.getByRole("button", { name: /Pay ₹699/ }).click();
  await expect(page.getByText(/You're booked/)).toBeVisible();
});

test("the doctor sees the session without client contact details and cancels it", async ({
  page,
  browser,
}) => {
  await logIn(page, DOCTOR.email, DOCTOR.password);
  await page.getByLabel("6-digit code").fill(await freshTotp(doctorSecret, used));
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/doctor$/);

  await page.getByRole("link", { name: "Sessions" }).click();
  const upcoming = page.locator("section", {
    has: page.getByRole("heading", { name: "Upcoming" }),
  });
  // The client left "what should your doctor call you" blank, so their name shows.
  await expect(upcoming.getByText(`Video with ${CLIENT.name}`)).toBeVisible();
  const html = await page.content();
  for (const detail of [CLIENT.email, CLIENT.phone]) {
    expect(html).not.toContain(detail);
  }

  await upcoming.getByRole("button", { name: /I need to cancel/ }).click();
  await page.getByLabel("Reason").selectOption("unwell");
  await page.getByRole("button", { name: "Cancel session" }).click();
  const past = page.locator("section", { has: page.getByRole("heading", { name: "Past" }) });
  await expect(past.getByText("Cancelled by you", { exact: true })).toBeVisible();
  await expect(past.getByText("Cancelled by client", { exact: true })).toBeVisible();

  // The client gets a full refund and a shortcut back to the same doctor.
  const client = await signedIn(browser, "client");
  await client.goto("/client/bookings");
  await client
    .getByRole("link", { name: /11:00\s*am/i })
    .first()
    .click();
  await expect(client.getByText(/Your doctor had to cancel/)).toBeVisible();
  await client.getByRole("link", { name: `Rebook with ${DOCTOR.name}` }).click();
  await expect(client.getByRole("heading", { name: DOCTOR.name })).toBeVisible();
  await client.close();

  // Calendar page explains exactly what goes into Google (no Google keys in tests).
  await page.getByRole("link", { name: "Calendar" }).click();
  await expect(
    page.getByText("No client name, contact details or anything else about the client."),
  ).toBeVisible();
  await expect(page.getByText("Calendar sync isn't available yet.")).toBeVisible();
  await logOut(page);
});

async function signedIn(browser: Browser, who: "doctor" | "admin" | "client"): Promise<Page> {
  const page = await (await browser.newContext({ timezoneId: "Asia/Kolkata" })).newPage();
  const creds = { doctor: DOCTOR, admin: ADMIN, client: CLIENT }[who];
  await logIn(page, creds.email, creds.password);
  if (who !== "client") {
    const secret = who === "doctor" ? doctorSecret : adminSecret;
    await page.getByLabel("6-digit code").fill(await freshTotp(secret, used));
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page).not.toHaveURL(/mfa/);
  }
  await expect(page).not.toHaveURL(/login|mfa/);
  return page;
}

/** Date and "HH:MM" in India time, `minutes` from now. */
function istClock(minutes: number): { date: string; time: string } {
  const when = new Date(Date.now() + minutes * 60_000);
  const date = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(when);
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(when);
  return { date, time };
}

test("a live chat session: messages arrive instantly, notes stay with the doctor", async ({
  browser,
}) => {
  const start = istClock(3);
  const end = istClock(63);
  test.skip(end.date !== start.date, "Session would cross midnight in India; run again later.");

  // Set up a session that is open right now: no minimum notice, extra hours starting now.
  const admin = await signedIn(browser, "admin");
  const settings = await apiCall(admin, "post", "/api/v1/admin/settings/", {
    lead_time_minutes: 0,
  });
  expect(settings.status()).toBe(201);
  const doctor = await signedIn(browser, "doctor");
  const extra = await apiCall(doctor, "post", "/api/v1/doctor/availability/exceptions/", {
    date: start.date,
    kind: "extra",
    start_time: start.time,
    end_time: end.time,
    offers_video: false,
    offers_chat: true,
  });
  expect(extra.status()).toBe(201);

  const client = await signedIn(browser, "client");
  const search = await apiCall(client, "post", "/api/v1/doctors/search/", {
    languages: ["hi"],
  });
  const doctorId = (await search.json()).results[0].id as string;
  // The doctor only offered video so far; the admin adds a chat fee.
  const fee = await apiCall(admin, "patch", `/api/v1/admin/doctors/${doctorId}/practice/`, {
    fee_chat_paise: 49900,
  });
  expect(fee.status()).toBe(200);
  const slotsRes = await apiCall(
    client,
    "get",
    `/api/v1/doctors/${doctorId}/slots/?session_type=chat&from=${start.date}&days=1`,
  );
  const slots = (await slotsRes.json()).slots as string[];
  const created = await apiCall(client, "post", "/api/v1/client/bookings/", {
    doctor: doctorId,
    session_type: "chat",
    start_at: slots[0],
  });
  expect(created.status()).toBe(201);
  const { booking, checkout } = await created.json();
  const paid = await apiCall(
    client,
    "post",
    `/api/v1/client/bookings/${booking.id}/pay/`,
    signCheckout(checkout.order_id),
  );
  expect(paid.status()).toBe(200);

  // Both open the session room and join.
  for (const page of [client, doctor]) {
    await page.goto(`/session/${booking.id}`);
    await expect(page.getByRole("heading", { name: "Need help right now?" })).toBeVisible();
    await page.getByRole("button", { name: "Join session" }).click();
    await expect(page.getByText("Connected")).toBeVisible();
  }

  // A message from the client appears on the doctor's screen without a refresh.
  const secret = "I have been feeling very low this week";
  await client.getByLabel("Message").fill(secret);
  await client.getByRole("button", { name: "Send" }).click();
  await expect(doctor.getByText(secret)).toBeVisible();
  await doctor.getByLabel("Message").fill("Thank you for telling me.");
  await doctor.getByLabel("Message").press("Enter");
  await expect(client.getByText("Thank you for telling me.")).toBeVisible();

  // The doctor's private note. The client never sees a notes panel.
  const note = "Low mood for two weeks; follow up next session";
  await doctor.getByLabel("New note").fill(note);
  await doctor.getByRole("button", { name: "Save note" }).click();
  await expect(doctor.getByText(note)).toBeVisible();
  await expect(client.getByText("Your private notes")).toHaveCount(0);
  const clientNotes = await apiCall(client, "get", `/api/v1/doctor/bookings/${booking.id}/notes/`);
  expect(clientNotes.status()).toBe(403);

  // The admin can see the booking but none of its content, and has no route to it.
  const adminRes = await apiCall(admin, "get", `/api/v1/admin/bookings/${booking.id}/`);
  const adminView = await adminRes.text();
  expect(adminView).not.toContain(secret);
  expect(adminView).not.toContain(note);
  for (const path of [
    `/api/v1/sessions/${booking.id}/messages/`,
    `/api/v1/doctor/bookings/${booking.id}/notes/`,
  ]) {
    expect((await apiCall(admin, "get", path)).status()).toBe(403);
  }
  await admin.goto(`/session/${booking.id}`);
  await expect(admin).toHaveURL(/\/admin\/doctors/);

  // DPDP access request: the client's own copy includes the chat and the doctor's note.
  await client.goto("/privacy");
  await client.getByRole("button", { name: "Prepare my data" }).click();
  const download = client.getByRole("link", { name: "Download your data" });
  await expect(download).toBeVisible();
  const exported = await (await client.request.get((await download.getAttribute("href"))!)).json();
  expect(exported.chat_messages.map((m: { body: string }) => m.body)).toContain(secret);
  expect(exported.clinical_notes.map((n: { body: string }) => n.body)).toContain(note);
  // The admin sees that a request happened, never what's in it.
  const queue = await (await apiCall(admin, "get", "/api/v1/admin/data-requests/")).text();
  expect(queue).toContain("access");
  expect(queue).not.toContain(secret);
  expect(queue).not.toContain(note);

  // Payouts and reports: the doctor's money on hold, the admin's numbers, no client data.
  await doctor.goto("/doctor/earnings");
  await expect(doctor.getByText(/waiting to be released/)).toBeVisible();
  await admin.goto("/admin/reports");
  await expect(admin.getByText("Completed sessions")).toBeVisible();
  await expect(admin.getByText("On hold now")).toBeVisible();
  const report = await (
    await apiCall(admin, "get", "/api/v1/admin/reports/summary/?from=2026-01-01&to=2026-12-31")
  ).text();
  expect(report).not.toContain(CLIENT.email);
});
