import type {
  BookingStatus,
  DocumentType,
  Sex,
  GenderPreference,
  PractitionerType,
  RegistrationBody,
  VerificationStatus,
} from "./types";

export const PRACTITIONER_LABELS: Record<PractitionerType, string> = {
  psychologist: "Psychologist",
  counsellor: "Counsellor",
  psychiatrist: "Psychiatrist",
};

export const BODY_LABELS: Record<RegistrationBody, string> = {
  rci: "Rehabilitation Council of India (RCI)",
  nmc: "National Medical Commission (NMC)",
  state_council: "State medical council",
};

/** Mirrors ALLOWED_BODIES in backend/apps/doctors/models.py. */
export const ALLOWED_BODIES: Record<PractitionerType, RegistrationBody[]> = {
  psychologist: ["rci"],
  counsellor: ["rci"],
  psychiatrist: ["nmc", "state_council"],
};

/** Counsellors have no mandatory register (decision 2026-11-27). */
export const REGISTRATION_REQUIRED: PractitionerType[] = ["psychologist", "psychiatrist"];

export const GENDER_LABELS: Record<GenderPreference, string> = {
  any: "No preference",
  female: "Female",
  male: "Male",
  non_binary: "Non-binary",
};

export const DOCUMENT_LABELS: Record<DocumentType, string> = {
  degree: "Degree certificate",
  registration_certificate: "Registration certificate",
  government_id: "Government ID",
  photo: "Profile photo",
  signature: "Signature for prescriptions",
};

export const SEX_LABELS: Record<Sex, string> = {
  female: "Female",
  male: "Male",
  other: "Other",
};

/** Mirrors required_documents() in backend/apps/doctors/services.py. */
export function requiredDocuments(type: PractitionerType): DocumentType[] {
  return REGISTRATION_REQUIRED.includes(type)
    ? ["degree", "registration_certificate", "government_id", "photo"]
    : ["degree", "government_id", "photo"];
}

export const STATUS_LABELS: Record<VerificationStatus, string> = {
  draft: "Not submitted yet",
  submitted: "Waiting for review",
  reupload_requested: "Changes requested",
  approved: "Approved",
  rejected: "Not approved",
  suspended: "Suspended",
};

export const MISSING_LABELS: Record<string, string> = {
  qualification: "Your qualification",
  registration_number: "Your registration number",
  registration_body: "Your registration body",
  languages: "At least one session language",
  fee: "A fee for video or chat sessions",
  ...DOCUMENT_LABELS,
};

export const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const BOOKING_STATUS_LABELS: Record<BookingStatus, string> = {
  pending_payment: "Waiting for payment",
  confirmed: "Confirmed",
  cancelled_client: "Cancelled by you",
  cancelled_doctor: "Cancelled by the doctor",
  no_show_client: "Missed",
  completed: "Completed",
  expired: "Not completed",
};

/** For doctors and admins, who aren't the client. */
export const BOOKING_STATUS_LABELS_NEUTRAL: Record<BookingStatus, string> = {
  ...BOOKING_STATUS_LABELS,
  cancelled_client: "Cancelled by client",
  cancelled_doctor: "Cancelled by doctor",
  no_show_client: "Client didn't join",
  expired: "Expired (unpaid)",
};

/** On the doctor's own screen. */
export const BOOKING_STATUS_LABELS_DOCTOR: Record<BookingStatus, string> = {
  ...BOOKING_STATUS_LABELS_NEUTRAL,
  cancelled_doctor: "Cancelled by you",
};

/** Mirrors DoctorCancelReason in backend/apps/bookings/models.py. */
export const DOCTOR_CANCEL_REASONS: Record<string, string> = {
  unwell: "I'm unwell",
  emergency: "Personal emergency",
  scheduling_conflict: "Scheduling conflict",
  other: "Other",
};
