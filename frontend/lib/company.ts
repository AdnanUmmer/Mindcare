/**
 * Company details shown on the legal and contact pages.
 *
 * TO FILL BEFORE LAUNCH (Adnan): every value in [brackets] is a placeholder. Razorpay
 * checks the website for these details (contact, terms, privacy, refund policy) before
 * activating live payments, and Indian rules expect a named grievance officer.
 */
export const COMPANY = {
  brand: "MindCare",
  legalName: "[Partnership firm's registered name]",
  address: "[Registered office address, city, state, PIN]",
  supportEmail: "[support@your-domain]",
  supportPhone: "[+91 phone for account and payment help]",
  supportHours: "Monday to Saturday, 10 am to 6 pm (India time)",
  gstin: "[GSTIN, if registered]",
  grievanceOfficer: {
    name: "[Grievance officer's name]",
    email: "[grievance@your-domain]",
    responseDays: 30, // DPDP: confirm with the lawyer (docs/STEP1_PROPOSAL.md, question 31)
  },
  jurisdiction: "[City], India",
  /** Must match TERMS_VERSION / PRIVACY_VERSION in backend/apps/accounts/serializers.py. */
  policyVersion: "2026-11-draft",
  lastUpdated: "28 November 2026",
} as const;

/** True while any placeholder is left, so pages can show a visible warning. */
export const HAS_PLACEHOLDERS = JSON.stringify(COMPANY).includes("[");
