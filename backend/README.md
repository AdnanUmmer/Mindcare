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
- **Clinical data:** the clinical key doesn't exist yet. It comes with the notes and chat
  milestone, behind its own KMS key.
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
| `GET/POST admin/settings/`, `GET/POST admin/cancellation-rules/` (POST creates a new version), `GET/POST admin/languages/`, `PATCH admin/languages/<code>/`, `GET/POST admin/specialties/`, `PATCH admin/specialties/<slug>/`, `PATCH admin/doctors/<id>/practice/`, `POST admin/clients/search/`, `GET admin/clients/<id>/`, `GET admin/audit-log/?action=&actor=&target_id=&before_seq=&limit=` | admin |

## Scheduling assumptions (Milestone 3) [CONFIRM]

- All times are India time (Asia/Kolkata).
- 50-minute sessions on a 60-minute grid (10-minute break). Clients see up to 28 days ahead.
- Slots inside the lead time (60 min) are hidden. Booked slots will be subtracted once
  bookings exist (`scheduling.services.busy_ranges`).
