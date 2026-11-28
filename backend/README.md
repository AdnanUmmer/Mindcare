# MindCare backend

Django 5.2 LTS + DRF on Python 3.12, PostgreSQL 16.

## Setup (Windows)

Keep the virtualenv **outside OneDrive**:

```powershell
py -3.12 -m venv $HOME\.venvs\mindcare
& $HOME\.venvs\mindcare\Scripts\python -m pip install -r requirements\dev.txt
```

## Tests

```powershell
& $HOME\.venvs\mindcare\Scripts\python -m pytest
```

With no `TEST_DATABASE_URL` set, the tests start an embedded Postgres (pgserver) in
`~/.mindcare/pgdata`. Set `TEST_DATABASE_URL` to use a real server, e.g. the one in
`infra/docker-compose.yml`.

Lint and format: `ruff check .` and `black .`

## Running locally

1. Copy `infra/.env.example` to `backend/.env` and fill in fresh keys.
2. `python manage.py migrate`
3. `python manage.py create_admin --email ... --phone ... --full-name ...` (password is prompted)
4. `python manage.py runserver`

## Security model (Step 2)

- **Roles:** client, doctor, admin. One role per account. Admins are created only by
  `create_admin`. `django.contrib.admin` is not installed.
- **MFA:** TOTP plus 10 single-use backup codes. Mandatory for doctors and admins, optional
  for clients. A password-only session reaches only `/auth/me`, `/auth/logout` and the MFA
  endpoints. It cannot replace an existing authenticator.
- **Encryption at rest:** AES-256-GCM per field, with the field name as associated data:
  - email, phone, name, display name and DOB use the PII keyring
  - credential documents use a separate document keyring
  - email and phone are found through HMAC blind indexes
- **Clinical data:** notes and chat use their own keyring (`MINDCARE_CLINICAL_KEYS`), with one
  wrapped data key per doctor-client pair. See Milestone 6 below.
- **Audit log:** append-only (ORM-level) and hash-chained. Metadata keys are allow-listed:
  IDs, statuses and field names, never content. In production, also grant the app's DB role
  only `INSERT, SELECT` on `audit_auditlog`.
- **Logging:** a redaction filter scrubs emails and phone numbers from every log line and
  traceback. Unhandled API errors log the exception type only.
- **Login protection:** django-axes locks an identifier+IP for 30 minutes after 5 failures,
  storing a keyed hash rather than the identifier. DRF throttles cover login, MFA and
  registration.

## API (v1)

| Endpoint | Who |
|---|---|
| `GET auth/csrf/` | anyone |
| `POST auth/register/client/`, `POST auth/register/doctor/`, `POST auth/login/` | anyone (CSRF-protected) |
| `GET auth/me/`, `POST auth/logout/`, `POST auth/mfa/totp/setup/`, `POST auth/mfa/totp/confirm/`, `POST auth/mfa/verify/` | signed in, MFA pending OK |
| `GET catalog/languages/`, `GET catalog/specialties/` | any verified user |
| `GET/PATCH doctor/profile/`, `POST doctor/profile/submit/`, `GET/POST doctor/documents/`, `DELETE doctor/documents/<id>/` | doctor |
| `GET admin/doctors/?status=`, `GET admin/doctors/<id>/`, `GET admin/doctors/<id>/documents/<doc>/file/`, `POST admin/doctors/<id>/{approve,reject,request-reupload,suspend,reinstate}/` | admin |
| `GET/POST doctor/availability/rules/`, `PATCH/DELETE doctor/availability/rules/<id>/`, `GET/POST doctor/availability/exceptions/`, `DELETE doctor/availability/exceptions/<id>/` | doctor |
| `GET/PATCH client/profile/`, `GET/POST client/language-alerts/`, `DELETE client/language-alerts/<id>/` | client |
| `POST doctors/search/` (filters in the body, never in the URL), `GET doctors/<id>/`, `GET doctors/<id>/slots/?session_type=&from=&days=`, `GET doctors/<id>/photo/` | client |
| `GET/POST client/bookings/`, `GET client/bookings/<id>/`, `POST client/bookings/<id>/pay/`, `GET client/bookings/<id>/cancel-quote/`, `POST client/bookings/<id>/cancel/` | client |
| `GET doctor/bookings/`, `POST doctor/bookings/<id>/{cancel,complete,no-show}/` | doctor |
| `GET admin/bookings/?status=`, `GET admin/bookings/<id>/`, `POST admin/bookings/<id>/fee-override/`, `POST admin/bookings/<id>/outcome/` | admin |
| `POST payments/razorpay/webhook/` | Razorpay (HMAC signature, no session) |
| `GET sessions/<booking>/`, `POST sessions/<booking>/join/`, `GET/POST sessions/<booking>/messages/`, WebSocket `ws/sessions/<booking>/` | that booking's client and doctor |
| `GET/POST doctor/bookings/<booking>/notes/`, `POST doctor/notes/<id>/amend/` | the doctor who wrote them |
| `GET doctor/calendar/`, `POST doctor/calendar/connect/`, `GET doctor/calendar/callback/`, `POST doctor/calendar/disconnect/` | doctor |
| `POST client/bookings/<id>/review/`, `GET doctors/<id>/reviews/` | client |
| `GET doctor/reviews/` | doctor |
| `GET admin/reviews/?hidden=`, `POST admin/reviews/<booking>/{hide,unhide}/` | admin |
| `GET/POST me/data-requests/`, `GET me/data-requests/<id>/export/` | client or doctor (own requests only) |
| `GET admin/data-requests/?status=`, `POST admin/data-requests/<id>/{complete,reject,correct}/` | admin |
| `GET doctor/payouts/`, `GET doctor/payouts/<id>/` | doctor (own statements) |
| `GET admin/payouts/?week=`, `GET admin/payouts/export.csv?week=`, `GET admin/reports/summary/?from=&to=` | admin |
| `GET/POST admin/settings/`, `GET/POST admin/cancellation-rules/` (POST creates a new version), `GET/POST admin/languages/`, `PATCH admin/languages/<code>/`, `GET/POST admin/specialties/`, `PATCH admin/specialties/<slug>/`, `PATCH admin/doctors/<id>/practice/`, `POST admin/clients/search/`, `GET admin/clients/<id>/`, `GET admin/audit-log/?action=&actor=&target_id=&before_seq=&limit=` | admin |

## Scheduling assumptions (Milestone 3) [CONFIRM]

- All times are India time (Asia/Kolkata).
- 50-minute sessions on a 60-minute grid (10-minute break). Clients see up to 28 days ahead.
- Slots inside the lead time (60 min) are hidden. Booked slots will be subtracted once
  bookings exist (`scheduling.services.busy_ranges`).

## Bookings and payments (Milestone 5)

Decisions of 2026-11-28: commission applies to cancellation fees too; the doctor's share
is moved by Razorpay Route **on hold** at payment and released when the session ends; the
admin records each doctor's Razorpay linked account ID (the doctor does KYC with Razorpay,
MindCare never sees bank details); the doctor marks completed or "client didn't join",
otherwise it auto-completes 24 hours after the end.

- **Holding a time:** booking creates a 10-minute hold and a Razorpay order. It locks the
  doctor and client rows and checks for overlaps. A partial unique index on (doctor,
  start) is the database backstop. Each client may hold at most 2 unpaid bookings.
  Postgres exclusion constraints were not used because the embedded test Postgres has no
  `btree_gist`.
- **Paying:** the browser posts Razorpay's signed result to `pay/`. The API checks the
  HMAC signature, fetches the payment from Razorpay, checks the order and amount,
  captures it if it's only authorised, then confirms. The webhook does the same if the
  browser never comes back. Both paths are idempotent. A payment that arrives after the
  time was taken is refunded in full.
- **Settlement:** every ending sets `charge_paise`, the amount the client finally pays.
  `payments.services.settle()` then refunds the rest, cuts the held transfer to the
  doctor's share of the charge, and releases it. Each step is recorded as Razorpay accepts
  it, so a retry after an outage only does what's left.
- **Privacy:** Razorpay `notes` carry the booking ID only. Checkout gets no prefill.
  Webhook payloads (which include the payer's email and phone) are never stored or logged.
  Doctor cancellations take a reason code, not free text. Admin override notes stay on
  the booking and never go into the audit log.

### Scheduled jobs

Celery beat runs these (see Milestone 7). The management commands do the same
work by hand: `expire_booking_holds`, `retry_settlements`, `complete_past_bookings`.

## Sessions, chat and notes (Milestone 6)

Decisions of 2026-11-28: video provider 100ms; notes are readable only by the doctor who
wrote them; chat can be sent only during the session and both can read it afterwards; a
session both people joined completes at its end time.

- **Who can see what:** every read and write goes through `apps.clinical.services`. It
  refuses admins unconditionally (and audits the attempt), then checks the requester is
  the booking's doctor or client, or the note's author. Admins have no endpoint for this
  data, and the permission classes block them before the service is reached.
- **Encryption:** each doctor-client pair has a `CareKey`: a random data key wrapped by
  the clinical master key. Bodies are AES-256-GCM, with the row ID as associated data, so
  ciphertext copied to another row won't decrypt. Rows are append-only: notes are amended
  by adding a row, and nothing can be updated or deleted through the ORM.
- **Session window:** 10 minutes before the start until 10 minutes after the end, for
  confirmed bookings only.
- **Video:** 100ms rooms in the India region, one per booking, named by booking ID. Each
  person gets a short-lived token for their role that expires when the window closes.
  100ms sees "Doctor" or "Client" and an opaque peer ID, never names or user IDs. Turn
  recording off in the 100ms template.
- **Chat:** messages are sent by `POST .../messages/`, so CSRF and permissions apply. A
  WebSocket at `/api/v1/ws/sessions/<booking>/` pushes them live to the two people. The
  socket checks the session cookie, MFA, the booking and the window, and only accepts
  connections from our own site. Production needs Redis (`REDIS_URL`) for the channel
  layer; `prod.py` refuses to start without it.
- **Serving:** Daphne (ASGI) serves HTTP and WebSockets. `manage.py runserver` uses it
  automatically. In production run `daphne config.asgi:application` behind the load
  balancer, with WebSocket upgrades enabled for `/api/v1/ws/`.
- **Completion:** `complete_past_bookings` now completes sessions both people joined at
  their end time. Run it every 10 minutes.

## Scheduler and Google Calendar (Milestone 7)

**Celery** (Redis broker, `REDIS_URL`). Run a worker and one beat process:

```powershell
celery -A config worker --pool=solo -l info   # --pool=solo is needed on Windows only
celery -A config beat -l info
```

| Task | Every |
|---|---|
| `apps.bookings.tasks.expire_holds` | 5 minutes |
| `apps.bookings.tasks.complete_sessions` | 10 minutes |
| `apps.bookings.tasks.retry_settlements` | 15 minutes |
| `apps.calendar_sync.tasks.retry_unsynced` | 15 minutes |
| `apps.privacy.tasks.purge_expired_exports` | hourly |
| `apps.privacy.tasks.purge_expired_clinical_records` | daily |
| `apps.payouts.tasks.build_weekly_statements` | Mondays 03:00 India time |

Run exactly one beat process. Each task is safe to repeat.

**Google Calendar.** The doctor connects their own calendar from Calendar in the app. The
OAuth scope is `calendar.events` only. Only the refresh token is stored, encrypted with the
PII keyring. Each confirmed booking adds an event titled "Session" at the booked time, with
no guests, no client details and no session type, marked private. Cancelled and expired
bookings remove theirs. Disconnecting removes upcoming events and revokes the token.
Google problems never block a booking: the event is retried every 15 minutes. If the
doctor removes MindCare's access in Google, the app shows "connect again".

Setup: create an OAuth client (type "Web application") in Google Cloud. Set the redirect
URI to `https://<your-site>/api/v1/doctor/calendar/callback/` and put the client ID,
secret and redirect URI in the environment.

## Reviews and DPDP (Milestone 8)

Decisions of 2026-11-28: reviews are shown as "Verified client"; admins can hide a review
with a reason but never edit it; data exports are automatic and only the requester can
download them (clients get their doctors' notes this way); erasure anonymises now and
purges clinical records after the retention period; clients and doctors can both make
requests.

- **Reviews:** one per completed session, within 30 days, no editing. The public view
  shows the month only, so a review can't be matched to a session time. Averages count
  visible reviews only.
- **Access:** the export is built straight away. It's stored encrypted (document keyring)
  and downloadable by the requester for `DATA_EXPORT_DAYS` (7); an hourly job deletes
  expired files. Admins see that a request happened, never its contents. Clinical
  content is read through `clinical.services.export_for_client`, which only the client
  can call.
- **Correction:** the client or doctor describes it, and an admin applies it (name,
  email, phone, DOB) or replies.
- **Erasure:** needs the password and is refused while sessions are upcoming. It
  happens straight away:
  - name, email, phone, DOB and display name are wiped, the blind indexes are freed and
    the password is made unusable
  - MFA devices, language alerts and preferences are removed
  - review text is removed (the rating stays)
  - a doctor's Google Calendar is disconnected
  - notes, chat and payment records stay, linked only to the anonymised account
- **Purge:** daily, `purge_expired_clinical_records` crypto-shreds pairs whose client was
  erased more than `CLINICAL_RETENTION_DAYS` (3 years, to confirm with a lawyer) ago. It
  empties the wrapped data key and deletes the notes and chat. This is the only code that
  deletes clinical rows.
- **Breach response:** see `docs/BREACH_RESPONSE.md` (draft).

## Payouts and reports (Milestone 9)

Razorpay Route moves each doctor's share when the session settles (decision of
2026-11-28). "Weekly payouts" (PRD §5) is a weekly **statement**:

- **Statements:** every Monday at 03:00 India time, `build_weekly_statements` creates one
  per doctor for the week just ended (Monday to Sunday, India time). Each line is a
  booking: charge, MindCare commission (also taken on cancellation and no-show fees),
  and the doctor's net. If a fee changes after its week's statement, for example an
  admin lowering a no-show fee, the difference appears as an "adjustment" line the
  following week. Building a week twice does nothing. To backfill a week:
  `python manage.py build_payout_statements --week 2026-01-05`.
- **Doctors** see their statements and line items (date, session type, amounts), never
  who the session was with, plus the money still on hold for sessions that haven't
  finished.
- **Admins** see a report for any range up to a year:
  - sessions, by start time
  - money (charged, commission, doctors' share), by settlement time
  - refunds
  - the total on hold now

  They also see each week's statements, with a CSV for accounting. CSV cells that look
  like spreadsheet formulas are neutralised.
