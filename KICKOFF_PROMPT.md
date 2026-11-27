# Claude Code kickoff prompt for MindCare

Paste this into Claude Code from inside the Project_Mindcare folder. Read CLAUDE.md and PRD.md first.

---

You are building MindCare, an India-only online therapy marketplace. Read CLAUDE.md and PRD.md in this folder before doing anything. They are binding.

Rules:
1. Build only what PRD.md specifies. If something is missing, stop and ask me.
2. Do not log, display, or send any clinical note, chat content, patient name, or condition outside the authorised user's own view.
3. Admin must never be able to read notes or chat. Enforce this in backend permissions and encryption.
4. Never hardcode secrets. Use environment variables.

Step 1 (do not write feature code yet):
- Confirm the stack in CLAUDE.md. List any objections.
- Propose the repository layout: /backend (Django + DRF), /frontend (Next.js App Router), /infra.
- Propose the data model for: User (with role), DoctorProfile, Language, Specialty, Availability, Booking, Session, Payment, Payout, CancellationRule, Review, ClinicalNote, ChatMessage, AuditLog. List fields and relationships. Mark which fields are encrypted.
- Stop and wait for my approval.

Step 2 (after approval): scaffold the backend with auth and roles, then the admin-verifiable doctor onboarding. Write tests for permissions before the feature. Report what passed and what did not.

Do not start video, chat, or payments until I say so.

---
