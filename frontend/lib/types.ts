// Shapes returned by the Django API. Kept in one place so a backend change shows up as a
// type error rather than a broken screen.

export type Role = "client" | "doctor" | "admin";

export interface Me {
  id: string;
  role: Role;
  email: string;
  phone: string;
  full_name: string;
  display_name: string;
  mfa_required: boolean;
  mfa_enrolled: boolean;
  mfa_verified: boolean;
}

export interface MfaState {
  mfa_required: boolean;
  mfa_enrolled: boolean;
  mfa_verified: boolean;
}

export interface Language {
  code: string;
  name: string;
}

export interface Specialty {
  slug: string;
  name: string;
}

export type PractitionerType = "psychologist" | "counsellor" | "psychiatrist";
export type RegistrationBody = "rci" | "nmc" | "state_council";
export type Gender = "female" | "male" | "non_binary";
export type GenderPreference = Gender | "any";
export type VerificationStatus =
  "draft" | "submitted" | "reupload_requested" | "approved" | "rejected" | "suspended";
export type DocumentType = "degree" | "registration_certificate" | "government_id" | "photo";
export type SessionType = "video" | "chat";

export interface VerificationEvent {
  action: string;
  from_status: VerificationStatus;
  to_status: VerificationStatus;
  reason: string;
  at: string;
}

export interface DoctorDocument {
  id: string;
  doc_type: DocumentType;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
  is_current: boolean;
}

export interface DoctorProfile {
  id: string;
  full_name: string;
  practitioner_type: PractitionerType;
  gender: Gender | "";
  qualification: string;
  bio: string;
  registration_number: string;
  registration_body: RegistrationBody | "";
  registration_state: string;
  languages: string[];
  specialties: string[];
  fee_video_paise: number | null;
  fee_chat_paise: number | null;
  verification_status: VerificationStatus;
  submitted_at: string | null;
  verified_at: string | null;
  events: VerificationEvent[];
}

export interface AdminDoctorListItem {
  id: string;
  full_name: string;
  practitioner_type: PractitionerType;
  registration_body: RegistrationBody | "";
  registration_number: string;
  verification_status: VerificationStatus;
  submitted_at: string | null;
}

export interface AdminDoctorDetail extends DoctorProfile {
  register_lookup_url: string | null;
  commission_bps_override: number | null;
  documents: DoctorDocument[];
}

export interface AvailabilityRule {
  id: string;
  weekday: number;
  start_time: string;
  end_time: string;
  offers_video: boolean;
  offers_chat: boolean;
  effective_from: string | null;
  effective_to: string | null;
}

export interface AvailabilityException {
  id: string;
  date: string;
  kind: "blocked" | "extra";
  start_time: string | null;
  end_time: string | null;
  offers_video: boolean;
  offers_chat: boolean;
}

export interface ClientProfile {
  preferred_languages: string[];
  gender_preference: GenderPreference;
  my_doctor: string | null;
}

export interface LanguageAlert {
  id: string;
  language: string;
  created_at: string;
  matched_at: string | null;
}

export interface PublicDoctor {
  id: string;
  full_name: string;
  practitioner_type: PractitionerType;
  qualification: string;
  bio: string;
  gender: Gender | "";
  registration_body: RegistrationBody | "";
  registration_number: string;
  languages: string[];
  specialties: string[];
  fee_video_paise: number | null;
  fee_chat_paise: number | null;
  photo_url: string | null;
  is_my_doctor: boolean;
  next_available_at: string | null;
}

export interface SearchResponse {
  results: PublicDoctor[];
  message: string | null;
  can_notify_languages: string[];
}
