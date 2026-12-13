# MindCare PRD v1 (draft, pending confirmation)

Status: DRAFT. Items marked [CONFIRM] need Adnan's sign-off before build.

## 1. Goal
Connect Indian clients with verified mental health professionals via pre-booked video and chat sessions, matched by language, specialty and availability.

## 2. Users and logins
Three separate logins, separate permissions:
- Client: sign up, find doctors, book, pay, join sessions, chat, leave reviews, manage repeat-doctor preference.
- Doctor: onboard, upload credentials, set availability, set languages, set fees, run sessions, write private notes. Psychiatrists can also write prescriptions (section 3).
- Admin: verify doctors, manage platform settings and rates, view operations data. Cannot read clinical notes or chat content.

## 3. Scope v1
In:
- Doctor onboarding with document upload and manual admin verification.
- Doctor profile: name, qualification, registration number and body (RCI or state medical council), specialties, languages, fees, availability, photo, short bio.
- Client search and filters: language, specialty, gender preference, price, availability.
  - Public website and browsing (decided by Adnan, 2026-11-28): a rich public landing page (how it works, areas of support, featured doctors, safety and privacy, FAQ, crisis help). Anyone can browse doctors, profiles, reviews, prices and open times without an account. Sign-up is asked for only when booking, then the visitor returns to that booking. Doctor list: photo cards with filters in a sidebar and sorting, plus an optional "Help me choose" quiz (area of support, language, budget, video or chat). About, How it works and For doctors pages are not in scope yet.
  - Demo site (decided by Adnan, 2026-12-13): until launch, the live site may run as a demo with sample doctors, stock photos and a "Demo site" banner on every page. In demo mode every sample doctor takes bookings, which are confirmed without Razorpay and move no money. Demo mode is refused with live Razorpay keys, and the sample data and demo mode come off before real clients use the site.
  - Doctor profile page: name, credentials, languages, fees, next free time and areas of support together at the top, the bio below, and on the right a month calendar with the open times for the next 4 weeks. Booked times are shown greyed out and can't be chosen. Picking a time and pressing Book goes straight to confirmation.
- Pre-booking only, with a 1-hour minimum lead time.
- Session types: video and chat.
- Payments via Razorpay. Platform commission on each completed session.
- Cancellation policy with fees (see section 5).
- Repeat-doctor preference: client can mark a doctor as "my doctor" and book them first.
- Session reminders: in-app, email, and SMS. Google Calendar event for the doctor with no patient details.
  - Email: sent over plain SMTP so the provider is a setting, not code. Gmail or Google Workspace first; Zoho ZeptoMail or Amazon SES later by changing settings only. (Decided by Adnan, 2026-11-28.)
  - SMS: MSG91. Off until the sender ID and templates are approved on TRAI DLT. (Decided by Adnan, 2026-11-28.)
  - Messages never contain the client's name, the doctor's notes, or anything about the client's condition. They say a session is booked, coming up or cancelled, with the time and a link into the app.
- In-session video with managed SDK. Chat stored encrypted.
- Doctor clinical notes: private to the doctor and the client's care record. Encrypted at field level.
- Digital prescriptions (decided by Adnan, 2026-12-13), under the Telemedicine Practice Guidelines 2020:
  - Only a psychiatrist can prescribe. Psychologists and counsellors never see the form. The backend checks every time that the doctor is this session's doctor, verified and not suspended, registered with the NMC or a state medical council with a number on file, has a current registration certificate and an uploaded signature, and that the session took place (from its start until 72 hours after its end). Admins can never read or write prescriptions.
  - Generic names only, with dose, frequency and duration. Medicine lists: List O in any session, List A only in a video session, List B only in a follow-up with the same doctor. Schedule X and NDPS medicines are refused, using a blocked list that admins manage (seeded with common benzodiazepines, stimulants and opioids; the lawyer must confirm it). The doctor confirms each prescription.
  - The prescription shows the doctor's name, qualification, registration and signature, the client's name, age and sex, the date, the diagnosis, the medicines and advice. It's stored encrypted like notes, can't be edited (corrections replace it and keep the original), and is downloaded as a PDF by the doctor and the client only. Never sent by email or SMS. Included in the client's data copy and erased with their account.
- Age and sex (decided by Adnan, 2026-12-13): clients give their date of birth and sex at sign-up (sex: female, male or other), can change them in Account, and must have both before booking, because prescriptions need them. Stored encrypted; never shown to admins.
- Reviews and ratings visible to all clients.
- Crisis banner and helpline on every session and booking screen.
- Admin dashboard (see section 6).

Out of v1:
- Audio-only calls. Instant booking. Insurance. Pharmacy delivery or e-pharmacy links. Group sessions. AI features. Languages beyond the list in section 4. Non-India clients.

## 4. Languages
Launch list [CONFIRM: Urdu is requested but not on Mannasukh's list of 10; suggest keeping Urdu and adding Telugu, Marathi, Bengali, Gujarati and Punjabi for parity]:
English, Hindi, Malayalam, Tamil, Kannada, Urdu.
Matching rule: client-selected language must be in doctor's language list. If zero doctors match, show a clear message and offer to notify when one joins. Do not show mismatches.

## 5. Money
- Commission: 15% of session fee, platform-retained. Benchmark: Mannasukh states therapists keep 85%. [CONFIRM]
- Default fees (editable in admin, floor and ceiling set by admin):
  - Video session, 50 min: default ₹599. Floor ₹399, ceiling ₹2,000. [CONFIRM]
  - Chat session, 50 min: default ₹399. Floor ₹299, ceiling ₹1,500. [CONFIRM]
- Cancellation policy [CONFIRM all]:
  - More than 24 hours before: free.
  - 1 to 24 hours before: 50% fee.
  - Less than 1 hour before or no-show: 100% fee.
  - Doctor cancellation: full refund plus priority rebooking. Priority rebooking means: the full refund goes out automatically, and the client gets a "Rebook with this doctor" shortcut (on the session page and in the cancellation email) that opens the same doctor's open times. The client pays for the new booking as usual. (Decided by Adnan, 2026-11-29, replacing the 2026-11-28 "carry the payment over" idea.)
- Payouts: weekly to doctor bank accounts after KYC. Refunds through Razorpay.
- Razorpay Route splits the payment at capture time.

## 6. Admin dashboard (must not need a developer for daily work)
- Doctor verification queue: view documents, register lookup link, approve, reject with reason, request re-upload.
- Doctor management: suspend, reinstate, edit fees within floor and ceiling, edit commission rate, edit languages.
- Client management: search, view account and booking history. No notes or chat access.
- Sessions: list, status, refunds, cancellation fee overrides with reason.
- Settings: commission rate, fee floor and ceiling, cancellation percentages, lead time, languages list, specialties list. All editable with audit log.
- Payouts and reports: payouts due, completed sessions, revenue, refunds.
- Audit log: every admin action recorded with who, when, what.

## 7. Verification
Manual in v1. Admin checks the registration number against the RCI register (psychologists) or the NMC or state medical council register (psychiatrists), and reviews uploaded documents. Automated checks are a v2 item.

## 8. Safety
- Crisis banner with helplines (Tele-MANAS 14416, iCall 9152987821, Vandrevala 1860-2662-345, AASRA 16000, emergency 112). Verify numbers before launch.
- Platform disclaimer: not for emergencies.
- Session timer with a 5-minute warning before end (requested by Mannasukh user feedback).
- Minors: v1 is for clients aged 18 and over only; sign-up refuses under-18s. A guardian-consent flow is a later version, after legal review. (Decided by Adnan, 2026-11-28.)

## 9. Privacy and security
- Field-level encryption for notes and chat, keys not accessible to the admin role.
- Mandatory MFA for doctors and admins.
- Argon2 password hashing, login rate limits, session expiry.
- Audit logs for all access to patient data.
- DPDP Act 2023 compliance: consent records, data access and deletion requests, breach response plan. Get a lawyer to review before launch.

## 10. Open questions
- Cancellation numbers in section 5 [CONFIRM].
- Languages list in section 4 [CONFIRM].
- Minor consent flow: DECIDED, 18+ only in v1 (section 8).
- Video SDK choice: DECIDED, 100ms.
- Prescriptions: the blocked-medicine list and the List O/A/B rules need a lawyer's review before launch [CONFIRM].
- Partnership firm's suitability for telemedicine fees: CLEARED by a CA (Adnan's confirmation, 2026-11-27). Keep the CA's written opinion on file.
