"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { istDate, istTime, istToday } from "@/lib/time";
import type { Availability, Enrollment, Instructor, Lesson, Vehicle } from "@/lib/types";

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
  const [address, setAddress] = useState("");

  const [availability, setAvailability] = useState<Availability | null>(null);
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [booked, setBooked] = useState<Lesson | null>(null);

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
    try {
      const lesson = await api<Lesson>("/lessons", {
        method: "POST",
        body: {
          enrollment_id: enrollmentId,
          starts_at: `${day}T${time}:00+05:30`,
          instructor_id: instructorId || null,
          vehicle_id: vehicleId || null,
          pickup,
          pickup_address: pickup ? address : null,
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

  if (loadError) return <ErrorBox error={loadError} />;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
      <form onSubmit={submit} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
        <h1 className="text-xl font-semibold">Book a lesson</h1>

        <label className="block text-sm">
          <span className="font-medium">Learner &amp; course</span>
          <select
            value={enrollmentId}
            onChange={(e) => {
              setEnrollmentId(e.target.value);
              setInstructorId("");
              setVehicleId("");
            }}
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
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
            <span className="mt-1 block text-xs text-slate-500">
              {enrollment.course.lesson_minutes} min lessons · {enrollment.countdown_display}
              {enrollment.lessons_remaining === 0 && (
                <b className="text-amber-700"> · next booking is an extra lesson (₹450)</b>
              )}
            </span>
          )}
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">
            <span className="font-medium">Date</span>
            <input type="date" value={day} onChange={(e) => setDay(e.target.value)} required className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2" />
          </label>
          <label className="block text-sm">
            <span className="font-medium">Start (IST)</span>
            <select value={time} onChange={(e) => setTime(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2">
              {TIMES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            <span className="font-medium">Instructor</span>
            <select value={instructorId} onChange={(e) => setInstructorId(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2">
              <option value="">Auto-assign</option>
              {instructorChoices.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.full_name} {i.gender === "female" ? "(F)" : ""} · {i.shift_start.slice(0, 5)}–{i.shift_end.slice(0, 5)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            <span className="font-medium">Vehicle</span>
            <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2">
              <option value="">Auto-assign</option>
              {vehicleChoices.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.registration_number} · {v.make_model}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={pickup} onChange={(e) => setPickup(e.target.checked)} />
          Pickup from home <span className="text-slate-500">(blocks 30 min travel before and after)</span>
        </label>
        {pickup && (
          <input
            placeholder="Pickup address"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            required
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
        )}

        <ErrorBox error={error} />

        <div className="flex gap-2">
          <button disabled={submitting || !enrollmentId} className="rounded-md bg-brand-600 px-4 py-2 font-medium text-white hover:bg-brand-700 disabled:opacity-50">
            {submitting ? "Booking…" : "Book lesson"}
          </button>
          <button type="button" onClick={checkAvailability} disabled={checking || !enrollmentId} className="rounded-md border border-slate-300 px-4 py-2 hover:bg-slate-50">
            {checking ? "Checking…" : "Show free slots"}
          </button>
        </div>

        {booked && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            <div className="font-semibold">
              Booked: {booked.learner.name}, {istDate(booked.starts_at)} {istTime(booked.starts_at)}–{istTime(booked.ends_at)} IST
            </div>
            <div>
              {booked.instructor.name} · {booked.vehicle.registration_number} · {booked.price_display}
              {booked.is_extra && <b className="ml-1 text-amber-700">EXTRA LESSON</b>}
            </div>
            {booked.assignment_note && <div className="mt-1 text-amber-800">{booked.assignment_note}</div>}
            <Link href="/timetable" className="mt-1 inline-block text-brand-700 underline">
              View timetable
            </Link>
          </div>
        )}
      </form>

      <aside className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <h2 className="mb-2 font-semibold">Free slots {availability && `· ${istDate(`${availability.date}T12:00:00+05:30`)}`}</h2>
        {!availability && <p className="text-slate-500">Choose a learner and date, then “Show free slots”. Slots are computed by the same rules the booking uses.</p>}
        {availability?.blocked_reason && (
          <p className="mb-2 rounded bg-amber-50 p-2 text-amber-800">
            <code>{availability.blocked_reason}</code>
          </p>
        )}
        <div className="grid max-h-[520px] grid-cols-3 gap-1.5 overflow-y-auto">
          {availability?.slots.map((s) => {
            const t = istTime(s.starts_at);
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
                className={`rounded border px-2 py-1 text-xs ${t === time ? "border-brand-500 bg-brand-50" : "border-slate-200 hover:bg-slate-50"} ${s.note ? "text-amber-700" : ""}`}
              >
                {t}
                <div className="truncate text-[10px] text-slate-500">{s.instructor.name.split(" ")[0]}</div>
              </button>
            );
          })}
        </div>
      </aside>
    </div>
  );
}
