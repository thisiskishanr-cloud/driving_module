// Mirrors the FastAPI response schemas (see /api/v1/openapi.json).

export type Role = "owner" | "office" | "instructor" | "learner" | "parent";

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
  course_review_rating?: number | null;
  course_review_text?: string | null;
  course_review_at?: string | null;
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
  /** null for theory and simulator lessons */
  vehicle: { id: string; registration_number: string; vehicle_type: string } | null;
  lesson_type: LessonType;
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
  login_email?: string | null;
  temp_password?: string | null;
}

export type LessonType = "on_road" | "theory" | "simulator" | "driving_test";

export const LESSON_TYPE_LABEL: Record<LessonType, string> = {
  on_road: "On-road",
  theory: "Theory",
  simulator: "Simulator",
  driving_test: "RTO test",
};

// ---- licence ---------------------------------------------------------------------------
export type CaseStatus = "ll_applied" | "ll_issued" | "test_booked" | "awaiting_verification" | "failed" | "passed";
export type BoardColumn = "ll_applied" | "waiting_30_days" | "test_booked" | "passed" | "failed";

export interface ExpiryBadge {
  ll_expiry_date: string;
  days_left: number;
  level: "ok" | "warning" | "critical" | "expired";
}

export interface TestAttempt {
  id: string;
  attempt_no: number;
  lesson_id: string;
  vehicle_id: string;
  vehicle_registration: string | null;
  test_date: string;
  starts_at: string;
  result: "pending" | "pass" | "fail" | "absent";
  document_reference: string | null;
  result_notes: string | null;
  recorded_by: string | null;
  recorded_at: string | null;
  verified_by: string | null;
  verified_at: string | null;
  learner_reported_result: "pass" | "fail" | null;
  learner_reported_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  counts_as_pass: boolean;
}

export interface ExtraLessonSuggestion {
  id: string;
  attempt_id: string;
  suggested_lessons: number;
  focus_skills: string[];
  retest_not_before: string;
  reason: string;
}

export interface LicenceCase {
  id: string;
  learner_id: string;
  learner_name: string;
  enrollment_id: string;
  course_name: string;
  vehicle_class: string;
  status: CaseStatus;
  column: BoardColumn;
  applied_on: string;
  application_number: string | null;
  ll_number: string | null;
  ll_issue_date: string | null;
  earliest_test_date: string | null;
  ll_expiry_date: string | null;
  test_window_open: boolean;
  retest_not_before: string | null;
  dl_number: string | null;
  passed_on: string | null;
  expiry_badge: ExpiryBadge | null;
  attempts: TestAttempt[];
  suggestions: ExtraLessonSuggestion[];
  readiness: Readiness | null;
}

// ---- progress --------------------------------------------------------------------------
export const SKILLS = ["clutch", "brake", "steering", "hill_start", "parking", "road_awareness"] as const;
export type Skill = (typeof SKILLS)[number];
export const SKILL_LABEL: Record<Skill, string> = {
  clutch: "Clutch",
  brake: "Braking",
  steering: "Steering",
  hill_start: "Hill start",
  parking: "Parking",
  road_awareness: "Road awareness",
};

export interface SkillRating extends Partial<Record<Skill, number | null>> {
  id: string;
  lesson_id: string;
  learner_id: string;
  instructor_id: string;
  instructor_name: string;
  vehicle_type: string;
  lesson_starts_at: string;
  comment: string | null;
}

export interface Readiness {
  formula_version: string;
  formula: string;
  vehicle_type: string;
  weights: { skills: number; practice: number };
  skills: {
    skill: Skill;
    ratings_used: { lesson_id: string; score: number }[];
    mean: number | null;
    normalised: number;
    meets_minimum: boolean;
  }[];
  skill_component: number;
  practice: {
    attempts_used: { attempt_id: string; finished_at: string; score_percent: number }[];
    best_recent_score: number | null;
    component: number;
  };
  exact_score: string;
  score: number;
  gates: { gate: string; rule: string; value: unknown; passed: boolean }[];
  ready_for_test: boolean;
  rated_lessons: number;
  inputs_hash: string;
}

export interface AttemptSummary {
  id: string;
  status: "in_progress" | "submitted" | "expired";
  started_at: string;
  finished_at: string | null;
  total_questions: number;
  correct_count: number | null;
  score_percent: number | null;
}

export interface ProgressSummary {
  learner_id: string;
  learner_name: string;
  vehicle_type: string;
  ratings: SkillRating[];
  attempts: AttemptSummary[];
  readiness: Readiness;
}

export interface AttemptQuestion {
  id: string;
  code: string;
  category: string;
  prompt: string;
  options: string[];
  chosen_index: number | null;
  correct_index: number | null;
  explanation: string | null;
  is_correct: boolean | null;
}

export interface PracticeAttempt extends AttemptSummary {
  learner_id: string;
  deadline_at: string;
  server_now: string;
  seconds_left: number;
  questions: AttemptQuestion[];
}

export interface RateableLesson {
  lesson_id: string;
  learner_id: string;
  learner_name: string;
  lesson_type: LessonType;
  vehicle_type: string;
  starts_at: string;
  starts_at_local: string;
  rated: boolean;
}

export const REPORT_SKILLS = [
  { key: "steering_control", label: "Steering control" },
  { key: "starting_and_stopping", label: "Starting and stopping" },
  { key: "gear_and_clutch_control", label: "Gear and clutch control" },
  { key: "road_positioning", label: "Road positioning" },
  { key: "turning_and_junctions", label: "Turning and junctions" },
  { key: "reversing", label: "Reversing" },
  { key: "parking", label: "Parking" },
  { key: "hill_starts", label: "Hill starts" },
  { key: "mirror_usage", label: "Mirror usage" },
  { key: "traffic_awareness", label: "Traffic awareness" },
  { key: "road_safety", label: "Road safety" },
] as const;

export type ReportSkillKey = (typeof REPORT_SKILLS)[number]["key"];
export type ReportSkillLevel = "needs_improvement" | "average" | "good" | "excellent";

export const REPORT_SKILL_LEVELS: { value: ReportSkillLevel; label: string }[] = [
  { value: "needs_improvement", label: "Needs Improvement" },
  { value: "average", label: "Average" },
  { value: "good", label: "Good" },
  { value: "excellent", label: "Excellent" },
];

export interface LearnerReport {
  id: string;
  learner_id: string;
  learner_name: string;
  instructor_id: string;
  instructor_name: string;
  lesson_id: string | null;
  lesson_date: string | null;
  lesson_type: string | null;
  skill_assessments: Partial<Record<ReportSkillKey, ReportSkillLevel>>;
  strengths: string | null;
  improvement_areas: string | null;
  observed_difficulties: string | null;
  additional_practice_skills: string | null;
  next_lesson_recommendations: string | null;
  overall_rating: number | null;
  learning_progress: string | null;
  instructor_remarks: string | null;
  report_status: "draft" | "submitted";
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

// ---------- 2C Money & Dashboard ----------

export type PaymentMethod = "cash" | "card" | "upi";

export interface BillLine {
  kind: "school_fee" | "govt_fee" | "extra_lesson" | "refresher_lesson";
  description: string;
  lesson_id: string | null;
  is_govt_fee: boolean;
  total_paise: number;
  base_paise: number;
  gst_paise: number;
  cgst_paise: number;
  sgst_paise: number;
  total_display: string;
}

export interface LedgerEntry {
  id: string;
  enrollment_id: string;
  learner_id: string;
  entry_type: "payment" | "refund";
  amount_paise: number;
  method: PaymentMethod;
  idempotency_key: string;
  reference: string | null;
  parent_entry_id: string | null;
  approved_by_id: string | null;
  refund_reason: string | null;
  recorded_at: string;
  amount_display: string;
}

export interface PaymentResult {
  entry: LedgerEntry;
  duplicate: boolean;
}

export interface TestOverride {
  id: string;
  enrollment_id: string;
  approved_by_id: string;
  reason: string;
  created_at: string;
}

export interface EnrollmentBill {
  enrollment_id: string;
  learner_id: string;
  learner_name: string;
  course_name: string;
  course_code: string;
  lines: BillLine[];
  school_fee_total_paise: number;
  govt_fee_total_paise: number;
  gst_total_paise: number;
  bill_total_paise: number;
  paid_total_paise: number;
  refunded_total_paise: number;
  net_paid_paise: number;
  balance_due_paise: number;
  max_prorated_refund_paise: number;
  ledger: LedgerEntry[];
  test_override: TestOverride | null;
  bill_total_display: string;
  net_paid_display: string;
  balance_due_display: string;
}

export interface TestRelease {
  enrollment_id: string;
  released: boolean;
  balance_due_paise: number;
  override: TestOverride | null;
}

export interface InstructorPayRow {
  instructor_id: string;
  instructor_name: string;
  rate_per_lesson_paise: number;
  include_late_cancel: boolean;
  include_no_show: boolean;
  payable_lesson_count: number;
  total_pay_paise: number;
  lesson_ids: string[];
  total_pay_display: string;
}

export interface DashboardCourseIncome {
  course_id: string;
  course_name: string;
  revenue_paise: number;
  gst_paise: number;
  net_revenue_paise: number;
  revenue_display: string;
}

export interface OwnerDashboard {
  period: "today" | "week" | "month";
  period_start_ist: string;
  period_end_ist: string;
  income_by_course: DashboardCourseIncome[];
  total_revenue_paise: number;
  govt_fee_excluded_paise: number;
  balance_due_total_paise: number;
  extra_lesson_income_paise: number;
  instructor_pay_due_paise: number;
  first_attempt_passed: number;
  first_attempt_total: number;
  first_attempt_pass_rate_percent: number;
  enquiries_converted: number;
  enquiries_total: number;
  enquiry_conversion_rate_percent: number;
}
export type DueBadge = "ok" | "due_soon" | "expired" | "due" | "missing";

export interface FleetProfile {
  fitness_expires_on: string;
  puc_expires_on: string;
  service_due_on: string;
  service_due_km: number;
  odometer_km: number;
  last_serviced_on: string | null;
  status: "available" | "broken_down";
  unavailable_since: string | null;
  unavailable_reason: string | null;
}

export interface VehicleCard {
  id: string;
  registration_number: string;
  make_model: string;
  vehicle_type: "car" | "two_wheeler";
  transmission: string;
  is_active: boolean;
  insurance_expires_on: string;
  profile: FleetProfile | null;
  badges: Record<"insurance" | "fitness" | "puc" | "service", DueBadge>;
  schedulable: boolean;
  blocked: { code: string; message: string } | null;
  upcoming_lessons: number;
  last_km_per_litre: string | null;
  open_items: number;
}

export interface FuelLog {
  id: string;
  filled_at: string;
  litres: string;
  odometer_km: number;
  amount_paise: number;
  km_since_last: number | null;
  km_per_litre: string | null;
  anomaly: boolean;
  anomaly_reason: string | null;
}

export interface Candidate {
  id: string;
  label: string;
  ok: boolean;
  reason_code: string | null;
  reason: string | null;
}

export interface AffectedLesson {
  lesson_id: string;
  starts_at: string;
  starts_at_local: string;
  learner_name: string;
  requires_woman_instructor: boolean;
  instructor_id: string;
  instructor_name: string;
  vehicle_id: string | null;
  vehicle_registration: string | null;
  lesson_type: LessonType;
  vehicles: Candidate[];
  instructors: Candidate[];
}

export interface Absence {
  id: string;
  instructor_id: string;
  instructor_name: string;
  starts_at: string;
  ends_at: string;
  reason: string;
  status: "pending" | "approved" | "rejected";
}

export interface Fine {
  id: string;
  vehicle_id: string;
  vehicle_registration: string;
  occurred_at: string;
  amount_paise: number;
  offence: string;
  challan_number: string;
  status: "attributed" | "unattributed";
  lesson_id: string | null;
  instructor_name: string | null;
  learner_name: string | null;
}

export type QueueKind =
  | "vehicle_breakdown"
  | "instructor_unavailable"
  | "fine_unattributed"
  | "fuel_anomaly"
  | "paper_due"
  | "service_due";

export interface QueueItem {
  id: string;
  kind: QueueKind;
  severity: "info" | "warning" | "critical";
  title: string;
  detail: string;
  vehicle_id: string | null;
  instructor_id: string | null;
  lesson_id: string | null;
  fine_id: string | null;
  due_on: string | null;
  status: "open" | "resolved";
  created_at: string;
  resolved_at: string | null;
  resolution: string | null;
}

export interface WaitlistOffer {
  id: string;
  starts_at: string;
  expires_at: string;
  instructor_id: string;
  vehicle_id: string | null;
  status: string;
}

export interface WaitlistEntry {
  id: string;
  learner_id: string;
  learner_name: string;
  enrollment_id: string;
  starts_at: string;
  starts_at_local: string;
  lesson_type: LessonType;
  status: "waiting" | "offered" | "booked" | "withdrawn" | "expired";
  position: number | null;
  lesson_id: string | null;
  offer: WaitlistOffer | null;
}
