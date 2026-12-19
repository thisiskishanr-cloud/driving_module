// Mirrors the FastAPI response schemas (see /api/v1/openapi.json).

export type Role = "owner" | "office" | "instructor" | "learner";

export interface Me {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  branch_id: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface Instructor {
  id: string;
  full_name: string;
  gender: "female" | "male" | "other";
  teaches: string[];
  shift_start: string;
  shift_end: string;
  weekly_off: number | null;
  licence_expires_on: string;
  is_active: boolean;
}

export interface Vehicle {
  id: string;
  registration_number: string;
  make_model: string;
  vehicle_type: "car" | "two_wheeler";
  insurance_expires_on: string;
  is_active: boolean;
}

export interface Course {
  id: string;
  code: string;
  name: string;
  vehicle_type: string;
  billing_mode: "package" | "per_lesson";
  lesson_count: number | null;
  lesson_minutes: number;
  price_display: string;
}

export interface Enrollment {
  id: string;
  learner_id: string;
  learner_name: string;
  course: Course;
  status: string;
  lessons_included: number | null;
  lessons_reserved: number;
  lessons_consumed: number;
  lessons_remaining: number | null;
  lessons_left_to_take: number | null;
  countdown_display: string;
  package_price_display: string | null;
}

export interface Learner {
  id: string;
  full_name: string;
  phone: string;
  email: string | null;
  gender: string;
  requires_woman_instructor: boolean;
  prefers_woman_instructor: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Lesson {
  id: string;
  enrollment_id: string;
  learner: { id: string; name: string };
  course: { id: string; name: string };
  instructor: { id: string; name: string; gender: string };
  vehicle: { id: string; registration_number: string; vehicle_type: string };
  starts_at: string;
  ends_at: string;
  block_start: string;
  block_end: string;
  duration_minutes: number;
  pickup: boolean;
  pickup_address: string | null;
  status: "scheduled" | "completed" | "cancelled" | "no_show";
  is_extra: boolean;
  price_display: string;
  consumed: boolean;
  refunded: boolean;
  flags: string[];
  countdown: {
    server_now: string;
    seconds_until_start: number;
    free_cancellation_until: string;
    cancellation_outcome_now: "refund" | "consumed" | "not_cancellable";
  } | null;
  assignment_note: string | null;
}

export interface Slot {
  starts_at: string;
  starts_at_local: string;
  instructor: { id: string; name: string; gender: string };
  vehicle: { id: string; registration_number: string; vehicle_type: string };
  note: string | null;
}

export interface Availability {
  date: string;
  lesson_minutes: number;
  blocked_reason: string | null;
  slots: Slot[];
}

export type EnquirySource = "call" | "walk_in" | "whatsapp";
export type WomanPreference = "required" | "preferred" | "none";
export type EnquiryStatus = "new" | "contacted" | "trial_booked" | "enrolled" | "lost";
export type DocType = "id_proof" | "address_proof" | "photos";
export type DocStatus = "pending" | "collected";

export interface Enquiry {
  id: string;
  branch_id: string;
  name: string;
  phone: string;
  source: EnquirySource;
  course_id: string;
  course: {
    id: string;
    code: string;
    name: string;
    vehicle_type: string;
    lesson_minutes: number;
  };
  preferred_time: string | null;
  pickup_needed: boolean;
  pickup_address: string | null;
  woman_instructor_preference: WomanPreference;
  consent_to_message: boolean;
  status: EnquiryStatus;
  lost_reason: string | null;
  notes: string | null;
  gender: string | null;
  email: string | null;
  date_of_birth: string | null;
  address: string | null;
  learner_id: string | null;
  enrollment_id: string | null;
  trial_lesson_id: string | null;
  converted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LearnerDocument {
  id: string;
  learner_id: string;
  doc_type: DocType;
  status: DocStatus;
  collected_at: string | null;
  notes: string | null;
}

export interface EnquiryConvertResult {
  enquiry: Enquiry;
  learner_id: string;
  enrollment_id: string;
  created_learner: boolean;
  created_enrollment: boolean;
  documents: LearnerDocument[];
}
