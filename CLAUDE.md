# MindCare: working rules for Claude Code

## What this is
MindCare is an India-only online therapy marketplace. Clients book pre-scheduled video or chat sessions with verified psychologists, counsellors and psychiatrists. The platform takes a commission per completed session. Built solo by Adnan, a partnership firm, for paying clients.

## Non-negotiable rules
1. Health data is sensitive. Never log clinical notes, chat content, or session content. Never put patient names, conditions, or notes into Google Calendar, emails, SMS, push notifications, or error messages.
2. Admin users must never be able to read clinical notes or chat content. Enforce this in the backend (permissions and encryption keys), not just in the UI.
3. Phone numbers and contact details of doctors and clients are never shown to the other party. All communication happens inside the app.
4. Do not build anything not in PRD.md. If a feature seems needed and is missing, stop and ask Adnan first.
5. Do not add a payment, calendar, or video integration except the ones named in PRD.md (Razorpay, Google Calendar API, the managed video SDK).
6. Never hardcode secrets. Use environment variables. Never commit .env files.
7. Every new endpoint needs authentication, role checks, and an audit log entry where it touches patient data.

## Stack (confirm before scaffolding)
- Backend: Django + Django REST Framework, PostgreSQL, Redis, Celery for scheduled reminders and payouts.
- Frontend: Next.js (App Router), TypeScript, Tailwind CSS.
- Auth: Django with email/phone + password, Argon2 hashing, mandatory MFA for doctors and admins, optional MFA for clients.
- Video: managed SDK (Daily.co or 100ms, to be chosen).
- Chat: Django Channels over WebSocket, with Redis as the channel layer.
- Payments: Razorpay, with Route for splitting fees between platform and doctor.
- Calendar: Google Calendar API, doctor's own calendar only, title "Session" with no patient details.
- Hosting: India region for database and storage.

## Coding standards
- Python: type hints, Black, Ruff. TypeScript strict mode.
- Tests: pytest for backend, Vitest and Playwright for frontend. Every money and permission path needs tests.
- Migrations are reviewed before applying. Never edit a migration that has run.
- Commit small, meaningful changes. Ask before running destructive commands.

## Language and UI
- UI text is English only.
- Session language is a matching field, not a translation feature. Do not build machine translation.
- Doctors list the languages they can conduct sessions in. Clients choose their preferred languages. Matching filters on this.

## Design
- Colours from the logo: deep navy for text, teal for primary actions, mint green for success and accents, soft off-white backgrounds. Calm, not clinical.
- Font: a clean sans-serif. Accessibility: WCAG AA contrast minimum.
- Must feel like a safe space: no countdown anxiety, a clear crisis helpline on every relevant page.
