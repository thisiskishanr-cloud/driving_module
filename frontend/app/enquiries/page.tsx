"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { ApiError, api } from "@/lib/api";
import type {
  Course,
  DocType,
  Enquiry,
  EnquiryConvertResult,
  EnquirySource,
  EnquiryStatus,
  Instructor,
  LearnerDocument,
  Page,
  Vehicle,
  WomanPreference,
} from "@/lib/types";

const COLUMNS: { status: EnquiryStatus; label: string; headerBg: string }[] = [
  { status: "new", label: "New", headerBg: "bg-sky" },
  { status: "contacted", label: "Contacted", headerBg: "bg-butter" },
  { status: "trial_booked", label: "Trial Booked", headerBg: "bg-lavender" },
  { status: "enrolled", label: "Enrolled", headerBg: "bg-mint" },
  { status: "lost", label: "Lost", headerBg: "bg-cream-dark" },
];

const SOURCE_STYLE: Record<EnquirySource, { label: string; cls: string }> = {
  whatsapp: { label: "WhatsApp", cls: "bg-mint text-ink" },
  call: { label: "Call", cls: "bg-butter text-ink" },
  walk_in: { label: "Walk-in", cls: "bg-lavender text-ink" },
};

const DOC_LABEL: Record<DocType, string> = {
  id_proof: "ID proof",
  address_proof: "Address proof",
  photos: "Photos",
};

function ageBadge(createdAt: string, status: EnquiryStatus): { label: string; cls: string } | null {
  if (status === "enrolled" || status === "lost") return null;
  const days = Math.max(0, Math.floor((Date.now() - new Date(createdAt).getTime()) / 86400000));
  if (days >= 3) return { label: `${days}d stale`, cls: "bg-rose text-ink" };
  if (days === 0) return { label: "Today", cls: "bg-cream text-ink-muted" };
  return { label: `${days}d`, cls: "bg-cream text-ink-muted" };
}

export default function EnquiriesPage() {
  const [enquiries, setEnquiries] = useState<Enquiry[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [docsByLearner, setDocsByLearner] = useState<Record<string, LearnerDocument[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  // New enquiry form state
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [source, setSource] = useState<EnquirySource>("whatsapp");
  const [hasLicence, setHasLicence] = useState<"no" | "yes">("no");
  const [courseId, setCourseId] = useState("");
  const [preferredTime, setPreferredTime] = useState("");
  const [pickupNeeded, setPickupNeeded] = useState(false);
  const [pickupAddress, setPickupAddress] = useState("");
  const [womanPref, setWomanPref] = useState<WomanPreference>("none");
  const [consent, setConsent] = useState(true);
  const [dob, setDob] = useState("");
  const [gender, setGender] = useState<"female" | "male" | "other">("female");
  const [notes, setNotes] = useState("");
  const [duplicateId, setDuplicateId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Drag & drop + modals
  const [dragId, setDragId] = useState<string | null>(null);
  const [lostTarget, setLostTarget] = useState<Enquiry | null>(null);
  const [lostReason, setLostReason] = useState("");
  const [trialTarget, setTrialTarget] = useState<Enquiry | null>(null);
  const [trialStartsAt, setTrialStartsAt] = useState("");
  const [trialInstructorId, setTrialInstructorId] = useState("");
  const [trialVehicleId, setTrialVehicleId] = useState("");
  const [convertTarget, setConvertTarget] = useState<Enquiry | null>(null);
  const [convertDob, setConvertDob] = useState("");
  const [createdCreds, setCreatedCreds] = useState<{ name: string; email: string; password: string } | null>(null);
  const [copiedCreds, setCopiedCreds] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [enqRes, courseRes, instrRes, vehRes] = await Promise.all([
        api<Page<Enquiry>>("/enquiries", { query: { limit: 200 } }),
        api<Course[]>("/courses"),
        api<Instructor[]>("/instructors"),
        api<Vehicle[]>("/vehicles"),
      ]);
      setEnquiries(enqRes.items);
      setCourses(courseRes);
      setInstructors(instrRes);
      setVehicles(vehRes);
      if (!courseId && courseRes.length > 0) {
        const first = courseRes.find((c) => c.code !== "REFRESHER") ?? courseRes[0];
        setCourseId(first.id);
      }

      const enrolledLearners = enqRes.items
        .filter((e) => e.status === "enrolled" && e.learner_id)
        .map((e) => e.learner_id as string);
      const uniqueLearners = [...new Set(enrolledLearners)];
      if (uniqueLearners.length > 0) {
        const entries = await Promise.all(
          uniqueLearners.map(async (lid) => {
            try {
              const docs = await api<LearnerDocument[]>(`/enquiries/learners/${lid}/documents`);
              return [lid, docs] as const;
            } catch (err) {
              if (err instanceof ApiError && err.code === "NOT_FOUND") {
                return [lid, []] as const;
              }
              throw err;
            }
          }),
        );
        setDocsByLearner(Object.fromEntries(entries));
      }
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function resetForm() {
    setName("");
    setPhone("");
    setSource("whatsapp");
    setHasLicence("no");
    const first = courses.find((c) => c.code !== "REFRESHER") ?? courses[0];
    setCourseId(first?.id ?? "");
    setPreferredTime("");
    setPickupNeeded(false);
    setPickupAddress("");
    setWomanPref("none");
    setConsent(true);
    setDob("");
    setNotes("");
    setDuplicateId(null);
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setDuplicateId(null);
    setError(null);
    try {
      await api<Enquiry>("/enquiries", {
        method: "POST",
        body: {
          name,
          phone,
          source,
          course_id: courseId,
          preferred_time: preferredTime || null,
          pickup_needed: pickupNeeded,
          pickup_address: pickupNeeded && pickupAddress ? pickupAddress : null,
          woman_instructor_preference: womanPref,
          consent_to_message: consent,
          gender,
          date_of_birth: dob || null,
          notes: notes || null,
        },
      });
      resetForm();
      setShowForm(false);
      await loadAll();
    } catch (err) {
      if (err instanceof ApiError && err.code === "DUPLICATE_OPEN_ENQUIRY") {
        setDuplicateId(String(err.body.details.existing_enquiry_id ?? ""));
      }
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMerge() {
    if (!duplicateId) return;
    setSubmitting(true);
    setError(null);
    try {
      await api<Enquiry>(`/enquiries/${duplicateId}/merge`, {
        method: "POST",
        body: {
          name: name || null,
          source,
          course_id: courseId || null,
          preferred_time: preferredTime || null,
          pickup_needed: pickupNeeded,
          pickup_address: pickupNeeded && pickupAddress ? pickupAddress : null,
          woman_instructor_preference: womanPref,
          consent_to_message: consent,
          gender,
          date_of_birth: dob || null,
          notes: notes || null,
        },
      });
      resetForm();
      setShowForm(false);
      await loadAll();
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleTransition(enquiryId: string, status: EnquiryStatus, reason?: string) {
    setError(null);
    try {
      await api<Enquiry>(`/enquiries/${enquiryId}/transition`, {
        method: "POST",
        body: { status, lost_reason: reason ?? null },
      });
      await loadAll();
    } catch (err) {
      setError(err);
    }
  }

  async function handleBookTrial(e: React.FormEvent) {
    e.preventDefault();
    if (!trialTarget) return;
    setError(null);
    try {
      await api(`/enquiries/${trialTarget.id}/book-trial`, {
        method: "POST",
        body: {
          starts_at: trialStartsAt,
          instructor_id: trialInstructorId || null,
          vehicle_id: trialVehicleId || null,
        },
      });
      setTrialTarget(null);
      setTrialStartsAt("");
      setTrialInstructorId("");
      setTrialVehicleId("");
      await loadAll();
    } catch (err) {
      setError(err);
    }
  }

  async function handleConvert(enquiry: Enquiry, overrideDob?: string) {
    if (!enquiry.date_of_birth && !overrideDob) {
      setConvertTarget(enquiry);
      setConvertDob("");
      return;
    }
    setError(null);
    try {
      const res = await api<EnquiryConvertResult>(`/enquiries/${enquiry.id}/convert`, {
        method: "POST",
        body: overrideDob ? { date_of_birth: overrideDob } : {},
      });
      setConvertTarget(null);
      setConvertDob("");
      setDocsByLearner((prev) => ({ ...prev, [res.learner_id]: res.documents }));
      if (res.login_email && res.temp_password) {
        setCreatedCreds({ name: enquiry.name, email: res.login_email, password: res.temp_password });
        setCopiedCreds(false);
      }
      await loadAll();
    } catch (err) {
      setError(err);
    }
  }

  async function toggleDocument(learnerId: string, doc: LearnerDocument) {
    const nextStatus = doc.status === "collected" ? "pending" : "collected";
    setError(null);
    try {
      const updated = await api<LearnerDocument>(`/enquiries/learners/${learnerId}/documents/${doc.doc_type}`, {
        method: "PATCH",
        body: { status: nextStatus },
      });
      setDocsByLearner((prev) => ({
        ...prev,
        [learnerId]: (prev[learnerId] ?? []).map((d) => (d.doc_type === doc.doc_type ? updated : d)),
      }));
    } catch (err) {
      setError(err);
    }
  }

  function onDropColumn(targetStatus: EnquiryStatus) {
    if (!dragId) return;
    const item = enquiries.find((e) => e.id === dragId);
    setDragId(null);
    if (!item || item.status === targetStatus) return;
    if (targetStatus === "lost") {
      setLostTarget(item);
      setLostReason("");
      return;
    }
    if (targetStatus === "trial_booked") {
      setTrialTarget(item);
      return;
    }
    if (targetStatus === "enrolled") {
      handleConvert(item);
      return;
    }
    handleTransition(item.id, targetStatus);
  }

  const eligibleCourses = courses.filter((c) =>
    hasLicence === "yes" ? c.code === "REFRESHER" || c.billing_mode === "per_lesson" : c.code !== "REFRESHER",
  );
  const visibleCourses = eligibleCourses.length > 0 ? eligibleCourses : courses;

  function onLicenceChange(val: "no" | "yes") {
    setHasLicence(val);
    const next = courses.filter((c) =>
      val === "yes" ? c.code === "REFRESHER" || c.billing_mode === "per_lesson" : c.code !== "REFRESHER",
    );
    const pool = next.length > 0 ? next : courses;
    if (!pool.some((c) => c.id === courseId)) {
      setCourseId(pool[0]?.id ?? "");
    }
  }

  const inputCls =
    "mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none";
  const labelCls = "block text-xs font-medium text-ink-muted";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Enquiry pipeline
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Drag cards or use action buttons to move leads from enquiry to enrollment.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((v) => !v)}
          className="rounded-[12px] bg-primary px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-primary-hover"
        >
          {showForm ? "Close form" : "+ New enquiry"}
        </button>
      </div>

      <ErrorBox error={error} />

      {duplicateId && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-line bg-butter p-4 text-sm text-ink">
          <span>An open enquiry already exists for this phone number.</span>
          <button
            type="button"
            onClick={handleMerge}
            disabled={submitting}
            className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
          >
            Merge into existing enquiry
          </button>
        </div>
      )}

      {showForm && (
        <form onSubmit={handleCreate} className="grid gap-4 rounded-[20px] border border-line bg-card p-6 sm:grid-cols-3">
          <div>
            <label className={labelCls}>Name *</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Phone *</label>
            <input
              required
              placeholder="+91 98470 00000"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className={labelCls}>Source *</label>
            <select value={source} onChange={(e) => setSource(e.target.value as EnquirySource)} className={inputCls}>
              <option value="whatsapp">WhatsApp</option>
              <option value="call">Call</option>
              <option value="walk_in">Walk-in</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Has driving licence? *</label>
            <select
              value={hasLicence}
              onChange={(e) => onLicenceChange(e.target.value as "no" | "yes")}
              className={inputCls}
            >
              <option value="no">No — new learner / needs licence</option>
              <option value="yes">Yes — already has a licence</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Course interest *</label>
            <select required value={courseId} onChange={(e) => setCourseId(e.target.value)} className={inputCls}>
              {visibleCourses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.price_display})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className={labelCls}>Preferred time</label>
            <input
              placeholder="e.g. Morning 07:00-09:00"
              value={preferredTime}
              onChange={(e) => setPreferredTime(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className={labelCls}>Woman instructor</label>
            <select value={womanPref} onChange={(e) => setWomanPref(e.target.value as WomanPreference)} className={inputCls}>
              <option value="none">No preference</option>
              <option value="preferred">Preferred</option>
              <option value="required">Required</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Date of birth</label>
            <input type="date" value={dob} onChange={(e) => setDob(e.target.value)} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Gender</label>
            <select
              value={gender}
              onChange={(e) => setGender(e.target.value as "female" | "male" | "other")}
              className={inputCls}
            >
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div className="flex flex-wrap items-end gap-4 pb-2">
            <label className="flex items-center gap-2 text-sm text-ink">
              <input
                type="checkbox"
                checked={pickupNeeded}
                onChange={(e) => setPickupNeeded(e.target.checked)}
                className="accent-primary"
              />
              Pickup needed
            </label>
            <label className="flex items-center gap-2 text-sm text-ink">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="accent-primary"
              />
              Consent to message
            </label>
          </div>
          {pickupNeeded && (
            <div className="sm:col-span-3">
              <label className={labelCls}>Pickup address</label>
              <input value={pickupAddress} onChange={(e) => setPickupAddress(e.target.value)} className={inputCls} />
            </div>
          )}
          <div className="sm:col-span-3">
            <label className={labelCls}>Notes</label>
            <input value={notes} onChange={(e) => setNotes(e.target.value)} className={inputCls} />
          </div>
          <div className="flex justify-end gap-2 sm:col-span-3">
            <button
              type="button"
              onClick={() => {
                resetForm();
                setShowForm(false);
              }}
              className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink hover:bg-cream-dark"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-[12px] bg-primary px-5 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
            >
              {submitting ? "Saving…" : "Save enquiry"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
          Loading enquiries…
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-5">
          {COLUMNS.map((col) => {
            const items = enquiries.filter((e) => e.status === col.status);
            return (
              <div
                key={col.status}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => onDropColumn(col.status)}
                className="flex min-h-[26rem] flex-col rounded-[20px] bg-cream-dark/55 p-2.5"
              >
                <div className={`mb-3 flex items-center justify-between rounded-[14px] px-3.5 py-2.5 ${col.headerBg}`}>
                  <span className="text-xs font-semibold text-ink">{col.label}</span>
                  <span className="rounded-full bg-card/80 px-2.5 py-0.5 text-xs font-semibold text-ink">
                    {items.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {items.length === 0 && (
                    <div className="rounded-[14px] border border-line bg-card/60 p-4 text-center text-xs text-ink-muted">
                      No enquiries
                    </div>
                  )}
                  {items.map((enq) => {
                    const docs = enq.learner_id ? docsByLearner[enq.learner_id] ?? [] : [];
                    const src = SOURCE_STYLE[enq.source];
                    const age = ageBadge(enq.created_at, enq.status);
                    return (
                      <div
                        key={enq.id}
                        draggable={enq.status !== "enrolled" && enq.status !== "lost"}
                        onDragStart={() => setDragId(enq.id)}
                        className="space-y-2.5 rounded-[16px] border border-line bg-card p-3.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-sm font-semibold text-ink">{enq.name}</div>
                            <div className="text-xs text-ink-muted">{enq.phone}</div>
                          </div>
                          <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${src.cls}`}>
                            {src.label}
                          </span>
                        </div>
                        <div className="text-xs text-ink">
                          <span className="font-medium">{enq.course.name}</span>
                          {enq.preferred_time && <div className="mt-0.5 text-ink-muted">Pref: {enq.preferred_time}</div>}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {age && (
                            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${age.cls}`}>
                              {age.label}
                            </span>
                          )}
                          {enq.pickup_needed && (
                            <span className="rounded-full bg-sky px-2 py-0.5 text-[10px] font-semibold text-ink">
                              Pickup
                            </span>
                          )}
                          {enq.woman_instructor_preference !== "none" && (
                            <span className="rounded-full bg-rose px-2 py-0.5 text-[10px] font-semibold text-ink">
                              Woman {enq.woman_instructor_preference}
                            </span>
                          )}
                          {enq.consent_to_message && (
                            <span className="rounded-full bg-mint px-2 py-0.5 text-[10px] font-semibold text-ink">
                              Msg OK
                            </span>
                          )}
                        </div>
                        {enq.notes && <p className="line-clamp-2 text-xs text-ink-muted">{enq.notes}</p>}
                        {enq.lost_reason && (
                          <p className="rounded-[12px] bg-rose/60 p-2 text-xs text-ink">Lost: {enq.lost_reason}</p>
                        )}

                        {enq.status === "enrolled" && docs.length > 0 && (
                          <div className="space-y-1 border-t border-line pt-2.5">
                            <div className="text-xs font-medium text-ink-muted">
                              Documents
                            </div>
                            {docs.map((d) => (
                              <button
                                key={d.id}
                                type="button"
                                onClick={() => enq.learner_id && toggleDocument(enq.learner_id, d)}
                                className="flex w-full items-center justify-between rounded-[10px] px-2 py-1 text-xs hover:bg-cream"
                              >
                                <span className="text-ink">{DOC_LABEL[d.doc_type]}</span>
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                    d.status === "collected" ? "bg-mint text-ink" : "bg-butter text-ink"
                                  }`}
                                >
                                  {d.status}
                                </span>
                              </button>
                            ))}
                          </div>
                        )}

                        <div className="flex flex-wrap gap-1.5 pt-0.5">
                          {enq.status === "new" && (
                            <button
                              type="button"
                              onClick={() => handleTransition(enq.id, "contacted")}
                              className="rounded-[12px] bg-primary px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-primary-hover"
                            >
                              Mark contacted
                            </button>
                          )}
                          {enq.status === "contacted" && (
                            <button
                              type="button"
                              onClick={() => setTrialTarget(enq)}
                              className="rounded-[12px] bg-lavender px-2.5 py-1.5 text-xs font-semibold text-ink hover:opacity-90"
                            >
                              Book trial
                            </button>
                          )}
                          {(enq.status === "contacted" || enq.status === "trial_booked") && (
                            <button
                              type="button"
                              onClick={() => handleConvert(enq)}
                              className="rounded-[12px] bg-primary px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-primary-hover"
                            >
                              Convert to learner
                            </button>
                          )}
                          {(enq.status === "new" || enq.status === "contacted" || enq.status === "trial_booked") && (
                            <button
                              type="button"
                              onClick={() => {
                                setLostTarget(enq);
                                setLostReason("");
                              }}
                              className="rounded-[12px] border border-line bg-cream px-2.5 py-1.5 text-xs font-medium text-ink-muted hover:bg-cream-dark hover:text-ink"
                            >
                              Lost
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {lostTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await handleTransition(lostTarget.id, "lost", lostReason);
              setLostTarget(null);
            }}
            className="w-full max-w-md space-y-4 rounded-[20px] border border-line bg-card p-6 shadow-float"
          >
            <div>
              <h2 className="text-lg font-semibold text-ink">Mark {lostTarget.name} as lost</h2>
            </div>
            <input
              required
              placeholder="Reason (required)"
              value={lostReason}
              onChange={(e) => setLostReason(e.target.value)}
              className={inputCls}
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setLostTarget(null)}
                className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-[12px] bg-rose px-4 py-2 text-sm font-semibold text-ink">
                Confirm lost
              </button>
            </div>
          </form>
        </div>
      )}

      {trialTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]">
          <form onSubmit={handleBookTrial} className="w-full max-w-md space-y-4 rounded-[20px] border border-line bg-card p-6 shadow-float">
            <div>
              <h2 className="text-lg font-semibold text-ink">Book trial for {trialTarget.name}</h2>
            </div>
            <div>
              <label className={labelCls}>Start time (IST) *</label>
              <input
                type="datetime-local"
                required
                value={trialStartsAt}
                onChange={(e) => setTrialStartsAt(e.target.value)}
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls}>Instructor (optional)</label>
              <select value={trialInstructorId} onChange={(e) => setTrialInstructorId(e.target.value)} className={inputCls}>
                <option value="">Auto-assign</option>
                {instructors.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.full_name} ({i.gender})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls}>Vehicle (optional)</label>
              <select value={trialVehicleId} onChange={(e) => setTrialVehicleId(e.target.value)} className={inputCls}>
                <option value="">Auto-assign</option>
                {vehicles
                  .filter((v) => v.vehicle_type === trialTarget.course.vehicle_type)
                  .map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.registration_number} · {v.make_model}
                    </option>
                  ))}
              </select>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setTrialTarget(null)}
                className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-[12px] bg-primary px-4 py-2 text-sm font-semibold text-white">
                Book trial
              </button>
            </div>
          </form>
        </div>
      )}

      {convertTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleConvert(convertTarget, convertDob);
            }}
            className="w-full max-w-md space-y-4 rounded-[20px] border border-line bg-card p-6 shadow-float"
          >
            <div>
              <h2 className="text-lg font-semibold text-ink">Convert {convertTarget.name} to learner</h2>
            </div>
            <p className="text-xs text-ink-muted">
              Date of birth is required to verify age eligibility for {convertTarget.course.name}.
            </p>
            <input
              type="date"
              required
              value={convertDob}
              onChange={(e) => setConvertDob(e.target.value)}
              className={inputCls}
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConvertTarget(null)}
                className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-[12px] bg-primary px-4 py-2 text-sm font-semibold text-white">
                Convert &amp; enroll
              </button>
            </div>
          </form>
        </div>
      )}

      {createdCreds && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]">
          <div className="w-full max-w-md space-y-4 rounded-[20px] border border-line bg-card p-6 shadow-float">
            <div>
              <h2 className="text-lg font-semibold text-ink">Learner account created</h2>
              <p className="mt-1 text-xs text-ink-muted">
                Share these sign-in details with <span className="font-semibold text-ink">{createdCreds.name}</span> so they can log in to FirstGear.
              </p>
            </div>
            <div className="divide-y divide-line rounded-[14px] border border-line bg-mist/60 text-sm">
              <div className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-xs font-medium text-ink-muted">Email / username</span>
                <code className="font-mono text-xs font-semibold text-ink">{createdCreds.email}</code>
              </div>
              <div className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-xs font-medium text-ink-muted">Password</span>
                <code className="font-mono text-xs font-semibold text-ink">{createdCreds.password}</code>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(
                    `FirstGear Login\nEmail: ${createdCreds.email}\nPassword: ${createdCreds.password}`,
                  );
                  setCopiedCreds(true);
                }}
                className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink hover:bg-cream-dark"
              >
                {copiedCreds ? "Copied" : "Copy credentials"}
              </button>
              <button
                type="button"
                onClick={() => setCreatedCreds(null)}
                className="rounded-[12px] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
