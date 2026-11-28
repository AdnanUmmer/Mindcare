# MindCare — Step 1 proposal (stack, layout, data model)

Status: AWAITING ADNAN'S APPROVAL. No feature code has been written.
Sources: CLAUDE.md, PRD.md v1 draft. Date: 2026-11-27.

---

## 1. Stack review

| Layer | CLAUDE.md choice | Verdict |
|---|---|---|
| Backend | Django + DRF, PostgreSQL, Redis, Celery | Agree. Pin Django 5.2 LTS (supported to 2028), Python 3.12/3.13. |
| Frontend | Next.js App Router, TS strict, Tailwind | Agree. |
| Auth | Email/phone + password, Argon2, MFA mandatory for doctor/admin | Agree. TOTP via `django-otp` + backup codes. Login rate limiting via `django-axes`. **Cookie sessions (HttpOnly, Secure, SameSite, CSRF), not JWT in localStorage.** |
| Chat | Django Channels + Redis channel layer | Agree. |
| Video | Daily.co or 100ms | Pending (PRD §10). Add data residency to the pricing check. No recording, ever. |
| Payments | Razorpay + Route | Agree, with a timing caveat (objection 5). |
| Calendar | Google Calendar API, title "Session" | Agree. |
| Hosting | "India region" | Provider not named — see objection 2. |

### Objections and gaps

1. **What "admin can't read notes/chat" can honestly guarantee.** With server-side encryption, the server must be able to decrypt to show notes to the doctor. So the guarantee is: *no admin-role code path and no admin credential can decrypt*. It is not a guarantee against someone with root on the production server plus KMS access (that is, the infra owner). Full protection against that needs end-to-end encryption in the browser, which adds a lot: key backup, lost-device recovery, multi-device, no server-side DPDP export. **Recommendation:** server-side envelope encryption for v1:
   - a separate KMS key for clinical data, with its IAM decrypt permission held only by the app's runtime role, never by a human admin's cloud login
   - per care-relationship data keys, bound to the KMS encryption context
   - every decrypt checked in code against the doctor/client relationship and recorded in the audit log
   - KMS decrypts recorded by the cloud provider's audit trail
   - **Django's built-in `/admin/` site switched off in production.** It ignores role rules. The PRD admin dashboard will be a custom Next.js UI over role-checked DRF endpoints.

2. **Providers not named in PRD.** These need a decision before they are used, per CLAUDE.md rule 5 / PRD rule 1:
   - Cloud: recommend **AWS ap-south-1 (Mumbai)**: RDS Postgres, ElastiCache Redis, S3 (private, SSE-KMS) for credential documents and photos, KMS, SES for email.
   - SMS gateway for reminders and phone verification. Any Indian SMS route needs **TRAI DLT registration** of sender ID and templates, which takes weeks. Start early.
   - Error monitoring (e.g. Sentry) only with PII scrubbing on and request bodies off. Or none in v1.
   None of these blocks Step 2 (local Docker Postgres/Redis, console email backend, no SMS).

3. **Counsellor verification is undefined.** PRD §7 covers psychologists (RCI) and psychiatrists (NMC/state council). Counsellors have no single statutory register in India. **Blocks Step 2 onboarding**: what documents/register do we require from counsellors?

4. **Repository location.** The folder is inside OneDrive and is not a git repo. OneDrive syncing `.venv`, `node_modules` and Postgres volumes causes file locks and slow syncs, and risks syncing a `.env`. **Recommend:** move to e.g. `C:\dev\mindcare`, `git init` there, private GitHub remote. I will not move anything without your OK.

5. **Razorpay Route timing.** PRD says "split at capture", but commission applies to *completed* sessions and cancellation fees/refunds happen after capture. **Recommend:** create the Route transfer at capture with `on_hold=true`, release it once the session completes (or the cancellation fee is settled), reverse it on refund. "Weekly payouts" = a weekly release-and-statement run. Razorpay settles linked accounts. Also: **does the platform take 15% of cancellation fees too?** (Needed before payments, not Step 2.)

6. **Session timer vs "no countdown anxiety".** Suggest a single gentle "5 minutes left" notice, no ticking countdown. Minor; for the session UI later.

7. **Out-of-scope flags, not building:** GST on commission / TCS as an e-commerce operator. Raise with the CA; it will affect invoicing later.

---

## 2. Repository layout

```
mindcare/
├── backend/
│   ├── pyproject.toml            # deps, Black, Ruff, pytest config
│   ├── manage.py
│   ├── config/
│   │   ├── settings/{base,dev,test,prod}.py   # all secrets from env
│   │   ├── urls.py  asgi.py (Channels)  wsgi.py  celery.py
│   ├── core/
│   │   ├── crypto/               # envelope encryption, blind index, KMS adapter (local fake for dev/test)
│   │   ├── permissions.py        # role + relationship permission classes
│   │   ├── logging.py            # PII/PHI redaction filter on all loggers
│   │   └── audit.py              # audit() helper, used by every patient-data endpoint
│   ├── apps/
│   │   ├── accounts/             # User, roles, auth, MFA, ClientProfile
│   │   ├── doctors/              # DoctorProfile, documents, verification
│   │   ├── catalog/              # Language, Specialty, PlatformSettings, CancellationRule
│   │   ├── scheduling/           # Availability, Booking
│   │   ├── consultations/        # Session (named to avoid clash with django.contrib.sessions)
│   │   ├── payments/             # Payment, Refund, RouteTransfer, Payout, webhooks   (later)
│   │   ├── clinical/             # ClinicalNote, ChatMessage, CareKey; isolated app  (later)
│   │   ├── reviews/
│   │   ├── notifications/        # reminders, calendar sync                          (later)
│   │   ├── privacy/              # DPDP consent records, data requests
│   │   └── audit/                # AuditLog
│   └── tests/                    # pytest; permission tests per endpoint
├── frontend/
│   ├── app/
│   │   ├── (public)/  (client)/  (doctor)/  (admin)/     # route groups per role
│   ├── components/  lib/api/  styles/
│   ├── tests/ (Vitest)   e2e/ (Playwright)
├── infra/
│   ├── docker-compose.yml        # local Postgres + Redis only
│   ├── terraform/                # AWS ap-south-1 (once approved)
│   └── .env.example              # names only, no values
├── docs/
└── .github/workflows/ci.yml      # lint, type-check, tests
```

`.gitignore` will cover `.env*` (except `.env.example`), venvs, `node_modules`, uploads.

---

## 3. Data model

### Conventions
- UUID primary keys everywhere (no guessable IDs). `created_at`/`updated_at` on all tables.
- Money as integer **paise** (`BigIntegerField`). Rates as **basis points** (1500 = 15%).
- Timestamps stored UTC (`timestamptz`), displayed in IST.
- Settings that affect money are **versioned rows**, and each booking snapshots the version in force. Changing a rate never rewrites history.
- Encryption markers:
  - 🔐 **PII**: encrypted with the PII key. App may decrypt for the owner and for admin where the PRD requires it (verification, account view). **Never shown to the other party.**
  - 🔒 **CLINICAL**: encrypted with a per care-relationship data key, wrapped by the separate clinical KMS key. Decryptable only in the clinical service, only for the doctor or client of that relationship. **No admin code path.**
  - `#` **blind index**: HMAC-SHA256 of the normalised value, for unique lookup without decrypting.
- No free-text "reason for visit" anywhere outside clinical tables, so condition data can't leak into bookings, emails or logs.

### 3.1 User
| Field | Type | Notes |
|---|---|---|
| id | UUID | |
| role | enum: client / doctor / admin | One role per account. A doctor who wants therapy uses a separate client account. |
| email | 🔐 PII | + `email_bidx` # unique |
| phone | 🔐 PII | + `phone_bidx` # unique, E.164 +91 |
| full_name | 🔐 PII | Never in calendar, SMS, email bodies, push, errors |
| display_name | 🔐 PII | What the doctor sees in-app for a client (can be a first name/alias) |
| password | Argon2 hash | |
| date_of_birth | 🔐 PII | For the minor check; flow pending [CONFIRM] |
| is_active, email_verified_at, phone_verified_at, last_login | | |
| mfa_enabled | bool | Enforced true for doctor/admin at login |
| deleted_at | nullable | DPDP erasure (soft-delete then purge job) |

Related: `django-otp` TOTPDevice/StaticDevice (secrets 🔐), `django-axes` attempt records (no passwords stored).

### 3.2 ClientProfile (1:1 User, role=client)
`preferred_languages` M2M Language · `gender_preference` (any/female/male) · `my_doctor` FK DoctorProfile nullable (PRD "repeat-doctor preference") · guardian consent fields **deferred until the minor flow is confirmed**.

### 3.3 DoctorProfile (1:1 User, role=doctor)
| Field | Notes |
|---|---|
| practitioner_type | psychologist / counsellor / psychiatrist |
| gender | for client gender-preference filter |
| qualification, bio, photo_key (S3 key) | public once approved |
| registration_number, registration_body (RCI / NMC / state council + state) | public-register data, not encrypted |
| specialties M2M Specialty · languages M2M Language | |
| fee_video_paise, fee_chat_paise | validated against current floor/ceiling |
| commission_bps_override | nullable; admin-editable per PRD §6 |
| verification_status | draft → submitted → approved / rejected / reupload_requested; plus suspended |
| verified_at, verified_by FK User(admin) | |
| razorpay_linked_account_id, kyc_status | bank details live at Razorpay, **not stored by us** |
| rating_avg, rating_count | denormalised from Review |

**DoctorDocument**: doctor FK · doc_type (degree, registration certificate, govt ID, other) · file_key (private S3, SSE-KMS, short-lived presigned URLs, admin view audited) · status · uploaded_at.
**DoctorVerificationEvent**: doctor FK · admin FK · action (approve/reject/request_reupload/suspend/reinstate) · reason · at. The doctor sees reasons; also mirrored to AuditLog.

### 3.4 Language / Specialty
`Language`: code (ISO 639), name, is_active, sort_order. `Specialty`: slug, name, is_active. Both admin-editable and audited.
**LanguageWaitlist** (PRD §4 "notify when one joins"): client FK · language FK · created_at · notified_at.

### 3.5 Availability
**AvailabilityRule**: doctor FK · weekday · start_time · end_time · session_types (video/chat) · effective_from / effective_to.
**AvailabilityException**: doctor FK · date · start/end · kind (blocked / extra).
Slots are computed (50 min) and never stored. Double-booking is prevented by a Postgres **exclusion constraint** on (doctor, time range) over active bookings.

### 3.6 PlatformSettings (versioned) and CancellationRule (versioned)
**PlatformSettings**: version · effective_from · commission_bps (1500) · video_fee floor/ceiling/default · chat_fee floor/ceiling/default · lead_time_minutes (60) · session_minutes (50) · created_by FK admin.
**CancellationRule**: version · effective_from · free_before_hours (24) · partial_from_hours (1) · partial_fee_bps (5000) · late_fee_bps (10000) · no_show_fee_bps (10000) · doctor_cancel_refund_bps (10000) · created_by.

### 3.7 Booking
| Field | Notes |
|---|---|
| client FK User · doctor FK DoctorProfile | |
| session_type | video / chat |
| start_at, end_at | must be ≥ now + lead_time |
| status | pending_payment, confirmed, cancelled_client, cancelled_doctor, no_show_client, completed, expired |
| fee_paise, commission_bps | snapshots |
| platform_settings FK, cancellation_rule FK | versions in force at booking |
| cancelled_at, cancelled_by FK, cancellation_fee_paise | |
| fee_override_paise, fee_override_reason, fee_override_by | admin override per PRD §6 |
| hold_expires_at | slot held during checkout |
| google_event_id | doctor calendar event ("Session", no details) |

### 3.8 Session (`consultations` app)
booking 1:1 · provider (daily / hms) · provider_room_id · doctor_joined_at · client_joined_at · started_at · ended_at · status (scheduled/live/ended). No recordings. No content.

### 3.9 Payment (+ Refund, RouteTransfer, WebhookEvent)
**Payment**: booking FK · razorpay_order_id · razorpay_payment_id (unique) · amount_paise · currency INR · status (created/authorized/captured/failed/refunded/partially_refunded) · captured_at. No card/UPI details stored. Razorpay `notes` carry only booking UUIDs.
**Refund**: payment FK · razorpay_refund_id · amount_paise · reason_code (enum, no free text with patient info) · initiated_by · status.
**RouteTransfer**: payment FK · doctor FK · amount_paise · razorpay_transfer_id · on_hold · released_at · reversed_at.
**RazorpayWebhookEvent**: event_id unique (idempotency) · type · received_at · processed_at · signature_valid.

### 3.10 Payout
doctor FK · period_start · period_end · gross_paise · commission_paise · refund_adjust_paise · net_paise · status (pending/released/settled/failed) · released_at.
**PayoutItem**: payout FK · booking FK · route_transfer FK · amount_paise.

### 3.11 Review
booking 1:1 (completed only) · client FK · doctor FK · rating 1–5 · text · created_at. Shown publicly as "Verified client": no name. Moderation not in PRD; question below.

### 3.12 Clinical (isolated `clinical` app)
**CareKey**: client FK · doctor FK · unique(client, doctor) · wrapped_dek · kms_key_id · key_version · created_at.
**ClinicalNote**: care_key FK · booking FK nullable · author FK doctor · body 🔒 CLINICAL (ciphertext + nonce + key_version) · created_at. **Append-only**: edits create an amendment row (`amends` FK) and never overwrite.
**ChatMessage**: session FK · care_key FK · sender FK User · body 🔒 CLINICAL · created_at · delivered_at · read_at. No previews in notifications ("You have a new message"). No attachments (not in PRD).
Access: every read goes through `clinical.services`, which checks requester ∈ {doctor, client of CareKey}, rejects role=admin unconditionally, writes AuditLog, then decrypts. The serializers never touch the raw model fields.

### 3.13 AuditLog
id · at · actor FK User nullable (system) · actor_role · action (enum, e.g. `doctor.approve`, `clinical_note.read`, `settings.update`) · target_type · target_id · ip · user_agent · metadata JSON (**allow-listed keys, IDs and before/after of non-PHI settings only**) · prev_hash · hash (tamper-evident chain).
Append-only at DB level: the app DB role has INSERT/SELECT only on this table.

### 3.14 Also required by PRD (not in your list)
- **Notification / Reminder**: user FK · booking FK · channel (in_app/email/sms) · template_code · scheduled_for · sent_at · status. Templates carry time and a link only: no names, no conditions.
- **CalendarConnection**: doctor FK · refresh_token 🔐 · calendar_id · connected_at.
- **ConsentRecord** (DPDP): user FK · consent_type · policy_version · granted_at · withdrawn_at.
- **DataRequest** (DPDP): user FK · type (access/correction/erasure) · status · timestamps.

---

## 4. Decisions needed

Blocking Step 2:
1. ~~Approve server-side envelope encryption (objection 1), or require end-to-end?~~ **APPROVED by Adnan, 2026-11-27: server-side envelope encryption.**
2. ~~Counsellor verification: which documents/register?~~ **DECIDED 2026-11-27:** counsellors upload a master's degree in counselling/psychology plus a government ID. Manual admin review, no register lookup. Registration number is optional for counsellors (required for psychologists and psychiatrists).
3. ~~Move repo out of OneDrive and `git init`?~~ **DECIDED 2026-11-27:** stay in OneDrive and `git init` here. Mitigations: Python virtualenv kept outside the synced folder, Postgres/Redis data in Docker volumes (not bind mounts), strict `.gitignore` for `.env*`.

Not blocking Step 2, needed later:
4. Cloud: AWS Mumbai OK? SMS gateway (start DLT registration) and email provider?
5. ~~Route on-hold timing, and does commission apply to cancellation fees?~~ **DECIDED
   2026-11-28:** transfer on hold at payment, released when the session completes or the
   fee is kept; 15% commission applies to cancellation fees; admin records the doctor's
   Razorpay linked account ID (KYC done with Razorpay); doctor marks the outcome, otherwise
   auto-complete after 24 hours.
6. ~~Clinical note visibility~~ **DECIDED 2026-11-28:** only the writing doctor reads notes;
   the client gets them through a DPDP access request; no sharing between doctors.
7. ~~Review moderation~~ **DECIDED 2026-11-28:** admins can hide (never edit) a review with
   a reason.
8. PRD [CONFIRM] items: languages, cancellation numbers, minor consent flow.

---

## 5. Build log and new open questions (2026-11-28)

Built: Step 2 (auth, roles, MFA, doctor onboarding), M3 (availability, client profile,
search), M4 (admin settings, catalog, doctor management, client accounts, audit log).
Not started, per instructions: video, chat, payments. Blocked: bookings (need payments),
reviews (need completed sessions), reminders (need email/SMS providers).

Frontend foundation (branch `frontend-foundation`): Next.js 16 screens for sign-up, login,
MFA, doctor onboarding and availability, client preferences and search, and admin
verification, settings and audit log. Covered by Vitest unit tests and Playwright journeys
that run against the real API.

Assumptions I made that need sign-off:
9. **Under-18s are blocked at signup** until the guardian-consent flow is defined. The error
   message points to Tele-MANAS 14416.
10. **"Reject" is final.** "Request re-upload" is the path for fixable problems.
11. **Doctors are notified of decisions in-app only** (status + reason) until an email
    provider is chosen.
12. **Slots:** 50-minute sessions on a 60-minute grid (10-minute break), visible up to 28 days
    ahead, all in IST.
13. **Search requires sign-in as a client.** No public browsing of doctors. Should a logged-out
    visitor be able to browse?
14. **Specialties list is empty.** Admin can add them, but what's the launch list?
15. **Language alerts** are matched when a doctor is approved, and shown in-app. Delivery by
    email/SMS waits for providers.
16. **Admin can see client email/phone** in client management ("view account", PRD §6). Doctors
    and clients never see each other's.
17. **Brand colours are placeholders.** The logo PDF only embeds a dark, colour-shifted
    preview, so the exact navy, teal and mint hex values need the source artwork.
18. **Terms and privacy text.** Sign-up records consent to versioned policies
    ("2026-11-draft"), but there are no policy pages to link to yet.
19. ~~Doctor profile screen shows open times read-only.~~ Booking is built (Milestone 5).

Milestone 5, bookings and Razorpay (branch `m5-bookings-payments`). Questions:
20. ~~What should doctors call a client who leaves "display name" blank?~~ **DECIDED
    2026-11-28: keep the full name.** The sign-up form tells clients this.
21. **"Priority rebooking" after a doctor cancels (PRD §5)** isn't defined. Today the client
    gets a full refund and rebooks normally. What should priority mean?
22. **Refund and booking notifications** are in-app only until email/SMS providers are
    chosen.
23. **Before going live with Razorpay:** test keys, Route enabled on the account, the
    webhook URL and secret, and linked accounts for each doctor. Nothing here has been
    run against Razorpay's real API yet; it's tested with a recorded fake.
24. **Weekly payout statements and reports (PRD §5, §6)** aren't built. Razorpay settles
    released transfers to linked accounts on its own schedule.

Milestone 6, sessions, chat and notes (branch `m6-sessions`). Decided 2026-11-28: 100ms
for video; notes are author-only; chat only during the session, history kept; a session
both people joined completes at its end time.

Before going live:
25. **100ms account:** app keys, a template with roles `doctor` and `client`, recording
    off, India region. Get written confirmation that media and data stay in India, and a
    DPA/BAA. The video call itself hasn't run against 100ms yet: there are no keys, so it's
    tested with a fake. Chat and notes are tested end to end.
26. **Production infrastructure:** Redis for chat, Daphne behind a load balancer that
    allows WebSockets, and the clinical master key in KMS (not an env var).
27. **DPDP access requests** (how a client gets their notes) aren't built. That's needed
    before launch, since it's the only way clients see their notes.

Milestone 7, scheduler and Google Calendar (branch `m7-scheduler-calendar`). Before going
live:
28. **Google OAuth verification:** `calendar.events` is a "sensitive" scope. Until Google
    verifies the app, which can take a few weeks, only up to 100 test users can connect and
    they see an "unverified app" warning. Start verification early. It needs a privacy
    policy URL and a home page.
29. **Celery in production:** one worker and exactly one beat process, both pointed at the
    same Redis as chat. Nothing has run against a real Redis or Google yet; it's tested with
    eager tasks and a fake Google.

Milestone 8, reviews and DPDP (branch `m8-reviews-dpdp`). Decided 2026-11-28: admins hide
reviews with a reason; exports are automatic and client-only, including notes; erasure
anonymises now and purges later; clients and doctors can both make requests.

For the lawyer before launch:
30. **Retention periods:** clinical records are kept 3 years after erasure
    (`CLINICAL_RETENTION_DAYS`). Payment records are kept indefinitely but linked only to
    the anonymised account. Confirm both, including GST/tax rules for payment records.
31. **Response time:** the admin screen shows a 30-day "answer by" date for requests.
    Confirm it against the DPDP Rules.
32. **Breach plan:** `docs/BREACH_RESPONSE.md` is a draft. Confirm the CERT-In 6-hour and
    DPDP Board notification timings, and name the people responsible.
33. **Consent withdrawal:** withdrawing consent to processing is handled as erasure today.
    Confirm that's acceptable, or whether a separate "withdraw consent" flow is needed.

Milestone 9, payouts and reports (branch `m9-payouts-reports`). "Weekly payouts" is a
weekly statement; Razorpay releases each doctor's share when the session ends. For your
accountant:
34. **Statement format:** check that the CSV columns suit your books (week, doctor,
    Razorpay linked account, sessions, charged, commission, doctor net, all in INR).
    Whether commission invoices to doctors and GST on commission are needed is a
    question for the CA.
35. **Settlement timing:** set the payout schedule for linked accounts in the Razorpay
    dashboard, for example weekly, so bank transfers line up with the statements.
