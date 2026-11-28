import type {
  DocumentType,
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
