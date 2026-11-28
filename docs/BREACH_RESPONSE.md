# MindCare personal data breach response plan

**Status: DRAFT for lawyer review (PRD §9).** Check the deadlines below against the
current DPDP Rules and CERT-In directions before launch.

## What counts

Any unauthorised access to, disclosure, change, loss or destruction of personal data.
That includes:
- clinical notes and chat
- names and contact details
- payment records
- credential documents
- audit logs

A lost laptop or leaked key counts even if no misuse is known.

## Who does what

| Role | Person | Backup |
|---|---|---|
| Incident lead (decides, communicates) | Adnan | _to be named_ |
| Technical lead (contain, investigate) | _to be named_ | |
| Legal adviser (notifications) | _the firm's lawyer_ | |

Keep phone numbers for these people outside MindCare's own systems.

## First hour: contain

1. Open an incident note (time-stamped, outside MindCare). Record what was seen, when and
   by whom. Don't copy any personal data into it.
2. Stop the leak:
   - rotate affected secrets (`DJANGO_SECRET_KEY`, Razorpay, 100ms, Google OAuth,
     database password)
   - revoke sessions (rotating `DJANGO_SECRET_KEY` logs everyone out)
   - disable compromised accounts
3. If keys may be exposed:
   - **PII:** add a new key version to `MINDCARE_PII_KEYS` and re-encrypt.
   - **Clinical or document keys:** rotate them in KMS.
   - **Blind index key:** rotating it needs a re-index.
4. Preserve evidence: the audit log is hash-chained (`apps.audit.services.verify_chain`).
   Export it and snapshot affected systems before changing them further.

## Within 6 hours

- Report to **CERT-In** if the incident is a reportable cyber security incident (CERT-In
  directions, April 2022: 6 hours). *Lawyer to confirm.*

## Without delay, and in detail within 72 hours

Under the DPDP Rules, the Data Protection Board and **each affected person** must be told
without delay, with a fuller report to the Board within 72 hours. *Lawyer to confirm the
current rules.*

What to tell affected people, in plain English:
- what happened
- when
- what data was involved
- what we've done
- what they can do
- who to contact

Send it in-app and by email. Don't include any clinical content in the notice.

## Afterwards

- Root cause and fixes, written up within 2 weeks.
- Use the audit log to see exactly whose data was accessed.
- Update this plan.
- Keep the incident record for at least the retention period the lawyer advises.

## Built-in safeguards that limit damage

- **Separate keys:** clinical notes and chat are encrypted per doctor–client pair under a
  separate master key. Admin accounts can't read them.
- **Encrypted contact details:** contact details are encrypted at rest. Logs scrub emails
  and phone numbers.
- **Card and UPI details:** Razorpay holds them. MindCare stores none.
- **Tamper-evident audit log:** the audit log is append-only and hash-chained, so it shows
  whether it has been altered.
