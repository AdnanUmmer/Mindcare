# MindCare frontend

Next.js 16 (App Router, Cache Components), TypeScript strict, Tailwind CSS 4.

## How it talks to the API

The browser only ever calls this site. `next.config.ts` rewrites `/api/*` to Django
(`API_ORIGIN`, default `http://127.0.0.1:8000`), so the session and CSRF cookies are
first-party and Django needs no CORS. `skipTrailingSlashRedirect` and the two rewrite rules
keep Django's trailing slashes intact. Without them every API call redirect-loops.

- `lib/api.ts` sends the CSRF token on unsafe methods and turns DRF errors into field errors.
  It never logs request or response bodies.
- Signed-in pages are client components wrapped in `<RequireRole>`, which sends people to
  login, MFA setup or MFA verify first. `proxy.ts` only skips straight to login when there's
  no session cookie at all. **Django enforces every rule on every request**; the UI guards
  only decide which screen to show.
- Search filters are POSTed in the body, never put in the URL.
- `Referrer-Policy: no-referrer` and `robots: noindex` are set for the whole app.

## Run locally (Windows)

1. Start the backend (see `backend/README.md`). Its `.env` needs
   `CSRF_TRUSTED_ORIGINS=http://localhost:3000`.
2. `copy .env.example .env.local` if Django isn't on `127.0.0.1:8000`.
3. `npm install`, then `npm run dev` and open http://localhost:3000.

## Checks

| Command                  | What                                     |
| ------------------------ | ---------------------------------------- |
| `npm run typecheck`      | strict TypeScript                        |
| `npm run lint`           | ESLint (Next rules)                      |
| `npx prettier --check .` | formatting                               |
| `npm test`               | Vitest unit and component tests          |
| `npm run test:e2e`       | Playwright journeys against the real API |

`npm run test:e2e` starts `backend/tests/e2e_server.py`, which needs the backend virtualenv
at `~/.venvs/mindcare`. The server starts on a fresh embedded Postgres each run, then
`next dev` starts on port 3100. Set `E2E_PYTHON` to use another interpreter, and
`TEST_DATABASE_URL` to use a real Postgres (as CI does).

## Design

The colours are tokens in `app/globals.css`: navy text, teal actions, mint success, off-white
background. All text pairs meet WCAG AA. The hex values match the description in CLAUDE.md;
**swap in the exact logo colours** once the source artwork is available (the PDF in the repo
only embeds a dark preview). The crisis banner (`components/crisis.tsx`) is on the search
and doctor pages. The emergency footer is on every page. **Re-verify the helpline numbers
before launch** (PRD §8).

## Not built yet

These wait on backend milestones: reviews, payouts and reports, and the admin
client-management screen. Terms and privacy pages also need their
final text before consent links can point anywhere.

Booking pays through Razorpay Checkout (`lib/razorpay.ts`), which gets the order only:
no prefill, no notes. The e2e tests replace Checkout's script with a stub that signs the
payment with the test secret, and the e2e API server uses a fake Razorpay, so the real
verify, confirm and refund code runs without a Razorpay account.

## Sessions

`/session/<booking id>` is the session room for both the client and the doctor. It shows
the crisis banner, a join button when the room opens (10 minutes before), the 100ms call
for video sessions (`components/video-room.tsx`, with the SDK loaded only on join), the
chat (`components/chat-panel.tsx`, live over a same-origin WebSocket through the `/api`
proxy), and, for the doctor only, their private notes. Near the end there's a single
"about 5 minutes left" notice and no countdown.
