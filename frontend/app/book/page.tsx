"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { ApiError, api } from "@/lib/api";
import { istDate, istTime, istToday } from "@/lib/time";
import {
  LESSON_TYPE_LABEL,
  type Availability,
  type Enrollment,
  type Instructor,
  type Lesson,
  type Vehicle,
  type WaitlistEntry,
} from "@/lib/types";

const TIMES = Array.from({ length: (20 - 6) * 4 }, (_, i) => {
  const m = 6 * 60 + i * 15;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
});

export default function BookPage() {
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loadError, setLoadError] = useState<unknown>(null);

  const [enrollmentId, setEnrollmentId] = useState("");
  const [day, setDay] = useState(istToday(1));
  const [time, setTime] = useState("07:00");
  const [instructorId, setInstructorId] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [pickup, setPickup] = useState(false);
  const [lessonType, setLessonType] = useState<"on_road" | "theory" | "simulator">("on_road");
  const onRoad = lessonType === "on_road";
  const [address, setAddress] = useState("");

  const [availability, setAvailability] = useState<Availability | null>(null);
  const [slotsOpen, setSlotsOpen] = useState(false);
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [booked, setBooked] = useState<Lesson | null>(null);
  const [waitlisted, setWaitlisted] = useState<WaitlistEntry | null>(null);

  useEffect(() => {
    Promise.all([
      api<Enrollment[]>("/enrollments", { query: { status: "active" } }),
      api<Instructor[]>("/instructors"),
      api<Vehicle[]>("/vehicles"),
    ])
      .then(([e, i, v]) => {
        setEnrollments(e);
        setInstructors(i);
        setVehicles(v);
        if (e.length) setEnrollmentId(e[0].id);
      })
      .catch(setLoadError);
  }, []);

  const enrollment = enrollments.find((e) => e.id === enrollmentId);
  const vehicleType = enrollment?.course.vehicle_type;
  // Show only plausible choices; the server still validates every rule.
  const instructorChoices = useMemo(
    () => instructors.filter((i) => !vehicleType || i.teaches.includes(vehicleType)),
    [instructors, vehicleType],
  );
  const vehicleChoices = useMemo(
    () => vehicles.filter((v) => !vehicleType || v.vehicle_type === vehicleType),
    [vehicles, vehicleType],
  );

  useEffect(() => {
    setAvailability(null);
  }, [enrollmentId, day, pickup]);

  useEffect(() => {
    if (slotsOpen && enrollmentId && !availability && !checking) {
      void checkAvailability();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slotsOpen, enrollmentId, day, pickup]);

  async function checkAvailability() {
    if (!enrollmentId) return;
    setChecking(true);
    setError(null);
    try {
      setAvailability(await api<Availability>("/lessons/availability", { query: { enrollment_id: enrollmentId, date: day, pickup } }));
    } catch (e) {
      setError(e);
    } finally {
      setChecking(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setBooked(null);
    setWaitlisted(null);
    try {
      const lesson = await api<Lesson>("/lessons", {
        method: "POST",
        body: {
          enrollment_id: enrollmentId,
          starts_at: `${day}T${time}:00+05:30`,
          instructor_id: instructorId || null,
          vehicle_id: onRoad ? vehicleId || null : null,
          pickup: onRoad && pickup,
          pickup_address: onRoad && pickup ? address : null,
          lesson_type: lessonType,
        },
      });
      setBooked(lesson);
      const refreshed = await api<Enrollment[]>("/enrollments", { query: { status: "active" } });
      setEnrollments(refreshed);
      setAvailability(null);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  // A full slot (no instructor or vehicle free) can be waitlisted; any other refusal cannot.
  const slotFull = error instanceof ApiError && ["NO_INSTRUCTOR_AVAILABLE", "NO_VEHICLE_AVAILABLE"].includes(error.code);

  async function joinWaitlist() {
    setSubmitting(true);
    try {
      const entry = await api<WaitlistEntry>("/fleet/waitlist", {
        method: "POST",
        body: { enrollment_id: enrollmentId, starts_at: `${day}T${time}:00+05:30`, lesson_type: lessonType },
      });
      setWaitlisted(entry);
      setError(null);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  if (loadError) return <ErrorBox error={loadError} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          Book a lesson
        </h1>
      </div>

      <div className="max-w-2xl space-y-5">
        <form onSubmit={submit} className="space-y-5 rounded-[20px] border border-line bg-card p-6">
          <label className="block">
            <span className="text-xs font-medium text-ink-muted">Learner &amp; course</span>
            <select
              value={enrollmentId}
              onChange={(e) => {
                setEnrollmentId(e.target.value);
                setInstructorId("");
                setVehicleId("");
              }}
              className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              required
            >
              {enrollments.length === 0 && <option value="">No active enrollments</option>}
              {enrollments.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.learner_name} — {e.course.name}
                </option>
              ))}
            </select>
            {enrollment && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink-muted">
                <span className="rounded-full bg-cream px-2.5 py-0.5 font-medium text-ink">
                  {enrollment.course.lesson_minutes} min lessons
                </span>
                <span>{enrollment.countdown_display}</span>
                {enrollment.lessons_remaining === 0 && (
                  <span className="rounded-full bg-peach px-2.5 py-0.5 font-semibold text-ink">
                    Next booking is an extra lesson (₹450)
                  </span>
                )}
              </div>
            )}
          </label>

          <label className="block">
            <span className="text-xs font-medium text-ink-muted">Lesson type</span>
            <select
              value={lessonType}
              onChange={(e) => setLessonType(e.target.value as typeof lessonType)}
              className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
            >
              <option value="on_road">On-road (needs a valid learner&apos;s licence)</option>
              <option value="theory">Theory class (no vehicle)</option>
              <option value="simulator">Simulator (no vehicle)</option>
            </select>
          </label>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Date</span>
              <input
                type="date"
                value={day}
                onChange={(e) => setDay(e.target.value)}
                required
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Start (IST)</span>
              <select
                value={time}
                onChange={(e) => setTime(e.target.value)}
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                {TIMES.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Instructor</span>
              <select
                value={instructorId}
                onChange={(e) => setInstructorId(e.target.value)}
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                <option value="">Auto-assign</option>
                {instructorChoices.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.full_name} {i.gender === "female" ? "(F)" : ""} · {i.shift_start.slice(0, 5)}–{i.shift_end.slice(0, 5)}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Vehicle</span>
              <select
                value={onRoad ? vehicleId : ""}
                disabled={!onRoad}
                onChange={(e) => setVehicleId(e.target.value)}
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none disabled:opacity-50"
              >
                <option value="">Auto-assign</option>
                {vehicleChoices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.registration_number} · {v.make_model}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="rounded-[12px] bg-cream/60 p-3.5">
            <label className={`flex items-center gap-2.5 text-sm font-medium text-ink ${onRoad ? "" : "opacity-50"}`}>
              <input
                type="checkbox"
                checked={onRoad && pickup}
                disabled={!onRoad}
                onChange={(e) => setPickup(e.target.checked)}
                className="h-4 w-4 accent-primary"
              />
              <span>Pickup from home</span>
              <span className="text-xs font-normal text-ink-muted">(blocks 30 min travel before &amp; after)</span>
            </label>
            {onRoad && pickup && (
              <input
                placeholder="Pickup address"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                required
                className="mt-3 w-full rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink focus:border-primary focus:outline-none"
              />
            )}
          </div>

          <ErrorBox error={error} />
          {slotFull && !instructorId && !vehicleId && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[16px] bg-lavender p-4 text-sm text-ink">
              <span>This slot is full. Join the waitlist and you are offered it first if a lesson is cancelled.</span>
              <button
                type="button"
                onClick={joinWaitlist}
                disabled={submitting}
                className="rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
              >
                Join waitlist
              </button>
            </div>
          )}
          {waitlisted && (
            <div className="rounded-[16px] bg-mint p-4 text-sm text-ink">
              On the waitlist for {istDate(waitlisted.starts_at)} {istTime(waitlisted.starts_at)} — position{" "}
              <b>#{waitlisted.position}</b>. It shows on the timetable for that day.
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button
              disabled={submitting || !enrollmentId}
              className="rounded-[12px] bg-primary px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
            >
              {submitting ? "Booking…" : "Book lesson"}
            </button>
          </div>

          {booked && (
            <div className="space-y-1.5 rounded-[20px] bg-mint p-4 text-sm text-ink">
              <div className="text-xs font-semibold text-ink-muted">Booking confirmed</div>
              <div className="font-semibold">
                {booked.learner.name} · {istDate(booked.starts_at)} {istTime(booked.starts_at)}–{istTime(booked.ends_at)} IST
              </div>
              <div className="text-xs text-ink-muted">
                {booked.instructor.name} · {booked.vehicle?.registration_number ?? LESSON_TYPE_LABEL[booked.lesson_type]} · {booked.price_display}
                {booked.is_extra && (
                  <span className="ml-2 rounded-full bg-peach px-2 py-0.5 text-[11px] font-semibold text-ink">
                    Extra lesson
                  </span>
                )}
              </div>
              {booked.assignment_note && <div className="text-xs font-medium text-ink">{booked.assignment_note}</div>}
              <Link href="/timetable" className="mt-1 inline-block text-xs font-semibold text-primary underline">
                View on timetable →
              </Link>
            </div>
          )}
        </form>

        <section className="rounded-[20px] border border-line bg-card text-sm">
          <button
            type="button"
            onClick={() => setSlotsOpen((prev) => !prev)}
            aria-expanded={slotsOpen}
            className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition-colors hover:bg-cream/40"
          >
            <div>
              <div className="text-sm font-semibold text-ink">
                Or pick from available slots
                {availability && ` · ${istDate(`${availability.date}T12:00:00+05:30`)}`}
              </div>
              <div className="text-xs text-ink-muted">
                {slotsOpen ? "Click any slot below to fill the start time" : "Expand to view open slots and select one in a click"}
              </div>
            </div>
            <span className="text-xs font-medium text-ink-muted">{slotsOpen ? "Hide ▲" : "Show ▼"}</span>
          </button>

          {slotsOpen && (
            <div className="border-t border-line px-5 pb-5 pt-4">
              {checking && !availability && (
                <p className="rounded-[12px] bg-cream/60 p-4 text-xs text-ink-muted">Loading available slots…</p>
              )}
              {!checking && !availability && (
                <p className="rounded-[12px] bg-cream/60 p-4 text-xs leading-relaxed text-ink-muted">
                  Choose a learner and date to view available slots.
                </p>
              )}
              {availability?.blocked_reason && (
                <p className="mb-3 rounded-[12px] bg-rose p-3 text-xs font-medium text-ink">
                  <code>{availability.blocked_reason}</code>
                </p>
              )}
              {availability && availability.slots.length === 0 && !availability.blocked_reason && (
                <p className="rounded-[12px] bg-butter p-3 text-xs text-ink">No free slots available on this date.</p>
              )}
              {availability && availability.slots.length > 0 && (
                <div className="grid max-h-[420px] grid-cols-3 gap-2 overflow-y-auto pr-1 sm:grid-cols-4">
                  {availability.slots.map((s) => {
                    const t = istTime(s.starts_at);
                    const isSelected = t === time;
                    return (
                      <button
                        type="button"
                        key={s.starts_at}
                        title={`${s.instructor.name} · ${s.vehicle.registration_number}${s.note ? ` · ${s.note}` : ""}`}
                        onClick={() => {
                          setTime(t);
                          setInstructorId("");
                          setVehicleId("");
                        }}
                        className={`rounded-[12px] border px-2.5 py-2 text-xs transition-colors ${
                          isSelected
                            ? "border-primary bg-primary text-white"
                            : s.note
                              ? "border-transparent bg-butter text-ink hover:opacity-90"
                              : "border-line bg-cream/50 text-ink hover:bg-cream-dark"
                        }`}
                      >
                        <div className="font-semibold">{t}</div>
                        <div className={`truncate text-[10px] ${isSelected ? "text-white/85" : "text-ink-muted"}`}>
                          {s.instructor.name.split(" ")[0]}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
