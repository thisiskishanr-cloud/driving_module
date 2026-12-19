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

const COLUMNS: { status: EnquiryStatus; label: string; accent: string }[] = [
  { status: "new", label: "New", accent: "border-t-sky-500" },
  { status: "contacted", label: "Contacted", accent: "border-t-amber-500" },
  { status: "trial_booked", label: "Trial Booked", accent: "border-t-violet-500" },
  { status: "enrolled", label: "Enrolled", accent: "border-t-emerald-500" },
  { status: "lost", label: "Lost", accent: "border-t-slate-400" },
];

const SOURCE_LABEL: Record<EnquirySource, string> = {
  whatsapp: "WhatsApp",
  call: "Call",
  walk_in: "Walk-in",
};

const DOC_LABEL: Record<DocType, string> = {
  id_proof: "ID proof",
  address_proof: "Address proof",
  photos: "Photos",
};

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
      if (!courseId && courseRes.length > 0) setCourseId(courseRes[0].id);

      const enrolledLearners = enqRes.items
        .filter((e) => e.status === "enrolled" && e.learner_id)
        .map((e) => e.learner_id as string);
      const uniqueLearners = [...new Set(enrolledLearners)];
      if (uniqueLearners.length > 0) {
        const entries = await Promise.all(
          uniqueLearners.map(async (lid) => {
            const docs = await api<LearnerDocument[]>(`/enquiries/learners/${lid}/documents`);
            return [lid, docs] as const;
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Enquiry Pipeline</h1>
          <p className="text-sm text-slate-500">
            Drag cards or use action buttons to move leads from enquiry to enrollment.
          </p>
        </div>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded-md bg-brand-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-brand-700"
        >
          {showForm ? "Close form" : "+ New Enquiry"}
        </button>
      </div>

      <ErrorBox error={error} />

      {duplicateId && (
        <div className="flex items-center justify-between rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <span>An open enquiry already exists for this phone number.</span>
          <button
            type="button"
            onClick={handleMerge}
            disabled={submitting}
            className="rounded-md bg-amber-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-800"
          >
            Merge into existing enquiry
          </button>
        </div>
      )}

      {showForm && (
        <form onSubmit={handleCreate} className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-600">Name *</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Phone *</label>
            <input
              required
              placeholder="+91 98470 00000"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Source *</label>
            <select
              value={source}
              onChange={(e) => setSource(e.target.value as EnquirySource)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="whatsapp">WhatsApp</option>
              <option value="call">Call</option>
              <option value="walk_in">Walk-in</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Course interest *</label>
            <select
              required
              value={courseId}
              onChange={(e) => setCourseId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.price_display})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Preferred time</label>
            <input
              placeholder="e.g. Morning 07:00-09:00"
              value={preferredTime}
              onChange={(e) => setPreferredTime(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Woman instructor</label>
            <select
              value={womanPref}
              onChange={(e) => setWomanPref(e.target.value as WomanPreference)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="none">No preference</option>
              <option value="preferred">Preferred</option>
              <option value="required">Required</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Date of birth</label>
            <input
              type="date"
              value={dob}
              onChange={(e) => setDob(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Gender</label>
            <select
              value={gender}
              onChange={(e) => setGender(e.target.value as "female" | "male" | "other")}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div className="flex items-end gap-4 pb-1">
            <label className="flex items-center gap-1.5 text-sm">
              <input
                type="checkbox"
                checked={pickupNeeded}
                onChange={(e) => setPickupNeeded(e.target.checked)}
              />
              Pickup needed
            </label>
            <label className="flex items-center gap-1.5 text-sm">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              Consent to message
            </label>
          </div>
          {pickupNeeded && (
            <div className="sm:col-span-3">
              <label className="block text-xs font-medium text-slate-600">Pickup address</label>
              <input
                value={pickupAddress}
                onChange={(e) => setPickupAddress(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
          )}
          <div className="sm:col-span-3">
            <label className="block text-xs font-medium text-slate-600">Notes</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div className="sm:col-span-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                resetForm();
                setShowForm(false);
              }}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
            >
              {submitting ? "Saving..." : "Save Enquiry"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="text-sm text-slate-500">Loading enquiries...</div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-5">
          {COLUMNS.map((col) => {
            const items = enquiries.filter((e) => e.status === col.status);
            return (
              <div
                key={col.status}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => onDropColumn(col.status)}
                className={`flex min-h-[26rem] flex-col rounded-lg border border-slate-200 border-t-4 ${col.accent} bg-slate-50 p-2.5`}
              >
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-800">{col.label}</span>
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                    {items.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {items.map((enq) => {
                    const docs = enq.learner_id ? docsByLearner[enq.learner_id] ?? [] : [];
                    return (
                      <div
                        key={enq.id}
                        draggable={enq.status !== "enrolled" && enq.status !== "lost"}
                        onDragStart={() => setDragId(enq.id)}
                        className="rounded-md border border-slate-200 bg-white p-3 shadow-xs space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="font-medium text-slate-900 text-sm">{enq.name}</div>
                            <div className="text-xs text-slate-500">{enq.phone}</div>
                          </div>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                            {SOURCE_LABEL[enq.source]}
                          </span>
                        </div>
                        <div className="text-xs text-slate-700">
                          <span className="font-medium">{enq.course.name}</span>
                          {enq.preferred_time && <div className="text-slate-500">Pref: {enq.preferred_time}</div>}
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {enq.pickup_needed && (
                            <span className="rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-800">
                              Pickup
                            </span>
                          )}
                          {enq.woman_instructor_preference !== "none" && (
                            <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-medium text-rose-800">
                              Woman {enq.woman_instructor_preference}
                            </span>
                          )}
                          {enq.consent_to_message && (
                            <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-800">
                              Msg OK
                            </span>
                          )}
                        </div>
                        {enq.notes && <p className="text-xs text-slate-600 line-clamp-2">{enq.notes}</p>}
                        {enq.lost_reason && (
                          <p className="rounded bg-slate-100 p-1.5 text-xs text-slate-700">
                            Lost: {enq.lost_reason}
                          </p>
                        )}

                        {enq.status === "enrolled" && docs.length > 0 && (
                          <div className="border-t border-slate-100 pt-2 space-y-1">
                            <div className="text-[11px] font-semibold uppercase text-slate-500">Documents</div>
                            {docs.map((d) => (
                              <button
                                key={d.id}
                                type="button"
                                onClick={() => enq.learner_id && toggleDocument(enq.learner_id, d)}
                                className="flex w-full items-center justify-between rounded px-1.5 py-1 text-xs hover:bg-slate-50"
                              >
                                <span>{DOC_LABEL[d.doc_type]}</span>
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                    d.status === "collected"
                                      ? "bg-emerald-100 text-emerald-800"
                                      : "bg-amber-100 text-amber-800"
                                  }`}
                                >
                                  {d.status}
                                </span>
                              </button>
                            ))}
                          </div>
                        )}

                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {enq.status === "new" && (
                            <button
                              type="button"
                              onClick={() => handleTransition(enq.id, "contacted")}
                              className="rounded bg-amber-600 px-2 py-1 text-xs font-medium text-white hover:bg-amber-700"
                            >
                              Mark Contacted
                            </button>
                          )}
                          {enq.status === "contacted" && (
                            <button
                              type="button"
                              onClick={() => setTrialTarget(enq)}
                              className="rounded bg-violet-600 px-2 py-1 text-xs font-medium text-white hover:bg-violet-700"
                            >
                              Book Trial
                            </button>
                          )}
                          {(enq.status === "contacted" || enq.status === "trial_booked") && (
                            <button
                              type="button"
                              onClick={() => handleConvert(enq)}
                              className="rounded bg-emerald-600 px-2 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                            >
                              Convert to Learner
                            </button>
                          )}
                          {(enq.status === "new" || enq.status === "contacted" || enq.status === "trial_booked") && (
                            <button
                              type="button"
                              onClick={() => {
                                setLostTarget(enq);
                                setLostReason("");
                              }}
                              className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-600 hover:bg-slate-100"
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
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await handleTransition(lostTarget.id, "lost", lostReason);
              setLostTarget(null);
            }}
            className="w-full max-w-md space-y-3 rounded-lg bg-white p-4 shadow-lg"
          >
            <h2 className="font-semibold">Mark {lostTarget.name} as Lost</h2>
            <input
              required
              placeholder="Reason (required)"
              value={lostReason}
              onChange={(e) => setLostReason(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setLostTarget(null)}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-md bg-slate-800 px-3 py-1.5 text-sm text-white">
                Confirm Lost
              </button>
            </div>
          </form>
        </div>
      )}

      {trialTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form onSubmit={handleBookTrial} className="w-full max-w-md space-y-3 rounded-lg bg-white p-4 shadow-lg">
            <h2 className="font-semibold">Book Trial Lesson for {trialTarget.name}</h2>
            <div>
              <label className="block text-xs font-medium text-slate-600">Start time (IST) *</label>
              <input
                type="datetime-local"
                required
                value={trialStartsAt}
                onChange={(e) => setTrialStartsAt(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">Instructor (optional)</label>
              <select
                value={trialInstructorId}
                onChange={(e) => setTrialInstructorId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
                <option value="">Auto-assign</option>
                {instructors.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.full_name} ({i.gender})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">Vehicle (optional)</label>
              <select
                value={trialVehicleId}
                onChange={(e) => setTrialVehicleId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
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
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-md bg-violet-600 px-3 py-1.5 text-sm text-white">
                Book Trial
              </button>
            </div>
          </form>
        </div>
      )}

      {convertTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleConvert(convertTarget, convertDob);
            }}
            className="w-full max-w-md space-y-3 rounded-lg bg-white p-4 shadow-lg"
          >
            <h2 className="font-semibold">Convert {convertTarget.name} to Learner</h2>
            <p className="text-xs text-slate-600">
              Date of birth is required to verify age eligibility for {convertTarget.course.name}.
            </p>
            <input
              type="date"
              required
              value={convertDob}
              onChange={(e) => setConvertDob(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConvertTarget(null)}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-md bg-emerald-600 px-3 py-1.5 text-sm text-white">
                Convert & Enroll
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
