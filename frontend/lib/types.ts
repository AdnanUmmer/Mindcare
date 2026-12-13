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
  email_verified: boolean;
  /** Clients only: needed on prescriptions (decision of 2026-12-13). */
  date_of_birth: string | null;
  sex: Sex | "";
}

export type Sex = "female" | "male" | "other";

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
export type DocumentType =
  "degree" | "registration_certificate" | "government_id" | "photo" | "signature";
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
  razorpay_account_id: string;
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
  accepts_bookings: boolean;
  rating_average: number | null;
  review_count: number;
}

export interface SearchResponse {
  results: PublicDoctor[];
  message: string | null;
  can_notify_languages: string[];
}

export type BookingStatus =
  | "pending_payment"
  | "confirmed"
  | "cancelled_client"
  | "cancelled_doctor"
  | "no_show_client"
  | "completed"
  | "expired";

export interface ClientBooking {
  id: string;
  doctor: { id: string; full_name: string; practitioner_type: PractitionerType };
  session_type: SessionType;
  start_at: string;
  end_at: string;
  status: BookingStatus;
  fee_paise: number;
  cancellation_fee_paise: number | null;
  refund_paise: number;
  hold_expires_at: string | null;
  checkout: Checkout | null;
  review: { rating: number; text: string; hidden: boolean; created_at: string } | null;
  can_review: boolean;
  created_at: string;
}

export interface Checkout {
  key_id: string;
  order_id: string;
  amount: number;
  currency: string;
  /** Demo sites (MINDCARE_DEMO_PAYMENTS): no Razorpay, no money moves. */
  demo?: boolean;
}

export interface DoctorBooking {
  id: string;
  client_name: string;
  session_type: SessionType;
  start_at: string;
  end_at: string;
  status: BookingStatus;
  fee_paise: number;
  cancellation_fee_paise: number | null;
}

export interface AdminBooking {
  id: string;
  doctor_id: string;
  doctor_name: string;
  client_id: string;
  session_type: SessionType;
  start_at: string;
  end_at: string;
  status: BookingStatus;
  fee_paise: number;
  commission_bps: number;
  cancellation_fee_paise: number | null;
  refund_paise: number;
  payment_status: string | null;
  settled_at: string | null;
  created_at: string;
}

export interface AdminBookingDetail extends AdminBooking {
  cancel_reason_code: string;
  fee_override_reason: string;
  outcome_reason: string;
  payments: {
    razorpay_order_id: string;
    razorpay_payment_id: string | null;
    amount_paise: number;
    status: string;
    captured_at: string | null;
    refunds: {
      razorpay_refund_id: string;
      amount_paise: number;
      reason_code: string;
      status: string;
      created_at: string;
    }[];
    transfer: {
      razorpay_transfer_id: string;
      amount_paise: number;
      reversed_paise: number;
      on_hold: boolean;
      released_at: string | null;
    } | null;
  }[];
}

export interface SessionSummary {
  booking_id: string;
  role: "client" | "doctor";
  session_type: SessionType;
  start_at: string;
  end_at: string;
  opens_at: string;
  closes_at: string;
  state: "upcoming" | "open" | "closed";
  booking_status: BookingStatus;
  other_party: string;
}

export interface JoinResult {
  role: "client" | "doctor";
  video: { room_id: string; auth_token: string; display_name: string } | null;
}

export interface ChatMessage {
  id: string;
  sender: "client" | "doctor";
  body: string;
  created_at: string;
}

export interface ClinicalNote {
  id: string;
  booking_id: string | null;
  amends: string | null;
  body: string;
  created_at: string;
}

// --- Prescriptions (decision of 2026-12-13) ---------------------------------------------

export type MedicineCategory = "O" | "A" | "B";

export interface Medicine {
  name: string;
  strength: string;
  dose: string;
  frequency: string;
  duration: string;
  instructions: string;
  category: MedicineCategory;
}

export interface Prescription {
  id: string;
  booking_id: string;
  created_at: string;
  supersedes: string | null;
  superseded: boolean;
  session_type: "video" | "chat";
  consult_kind: "first" | "follow_up";
  prescriber: {
    name: string;
    qualification: string;
    registration_body: RegistrationBody;
    registration_number: string;
  };
  patient: { name: string; age: number; sex: Sex };
  diagnosis: string;
  medicines: Medicine[];
  advice: string;
  follow_up: string;
}

export interface DoctorPrescriptions {
  /** Only psychiatrists ever prescribe; other doctors aren't shown the form. */
  psychiatrist: boolean;
  eligible: boolean;
  problems: string[];
  session_type: "video" | "chat";
  follow_up: boolean;
  categories: Record<MedicineCategory, string>;
  results: Prescription[];
}

export interface BlockedMedicine {
  id: number;
  name: string;
  reason: string;
  created_at: string;
}
