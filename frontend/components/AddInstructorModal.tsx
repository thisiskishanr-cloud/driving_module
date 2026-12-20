"use client";

import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import type { Instructor } from "@/lib/types";

export function AddInstructorModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (instructor: Instructor) => void;
}) {
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [gender, setGender] = useState<"female" | "male" | "other">("male");
  const [licenceNumber, setLicenceNumber] = useState("");
  const [licenceExpiresOn, setLicenceExpiresOn] = useState("2028-12-31");
  const [teachesCar, setTeachesCar] = useState(true);
  const [teachesTwoWheeler, setTeachesTwoWheeler] = useState(true);
  const [shiftStart, setShiftStart] = useState("07:00");
  const [shiftEnd, setShiftEnd] = useState("15:00");
  const [weeklyOff, setWeeklyOff] = useState<string>("6");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (!open) return null;

  const teaches: ("car" | "two_wheeler")[] = [];
  if (teachesCar) teaches.push("car");
  if (teachesTwoWheeler) teaches.push("two_wheeler");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (teaches.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api<Instructor>("/instructors", {
        method: "POST",
        body: {
          full_name: fullName.trim(),
          phone: phone.trim(),
          gender,
          licence_number: licenceNumber.trim(),
          licence_expires_on: licenceExpiresOn,
          teaches,
          shift_start: `${shiftStart}:00`,
          shift_end: `${shiftEnd}:00`,
          weekly_off: weeklyOff === "" ? null : Number(weeklyOff),
          login: email.trim() && password ? { email: email.trim(), password } : null,
        },
      });
      setFullName("");
      setPhone("");
      setLicenceNumber("");
      setEmail("");
      setPassword("");
      onCreated(created);
      onClose();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-instructor-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-[20px] border border-line bg-card p-6 shadow-xl">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div>
            <h2 id="add-instructor-title" className="text-lg font-semibold text-ink">
              Add new instructor
            </h2>
            <p className="text-xs text-ink-muted">
              Added instructors appear immediately in Timetable, Book lesson preferences, and Fleet.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-[10px] p-1.5 text-ink-muted hover:bg-cream hover:text-ink"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        <form onSubmit={submit} className="space-y-3 text-sm">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Full name</span>
              <input
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Suresh Menon"
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Phone</span>
              <input
                required
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 9876543210"
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Gender</span>
              <select
                value={gender}
                onChange={(e) => setGender(e.target.value as typeof gender)}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Licence number</span>
              <input
                required
                minLength={4}
                value={licenceNumber}
                onChange={(e) => setLicenceNumber(e.target.value)}
                placeholder="KL07-INST-101"
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Licence expiry</span>
              <input
                type="date"
                required
                value={licenceExpiresOn}
                onChange={(e) => setLicenceExpiresOn(e.target.value)}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Shift start (IST)</span>
              <input
                type="time"
                required
                value={shiftStart}
                onChange={(e) => setShiftStart(e.target.value)}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Shift end (IST)</span>
              <input
                type="time"
                required
                value={shiftEnd}
                onChange={(e) => setShiftEnd(e.target.value)}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Weekly off</span>
              <select
                value={weeklyOff}
                onChange={(e) => setWeeklyOff(e.target.value)}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                <option value="">None</option>
                <option value="0">Monday</option>
                <option value="1">Tuesday</option>
                <option value="2">Wednesday</option>
                <option value="3">Thursday</option>
                <option value="4">Friday</option>
                <option value="5">Saturday</option>
                <option value="6">Sunday</option>
              </select>
            </label>
          </div>

          <div className="rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5">
            <div className="mb-1.5 text-xs font-medium text-ink-muted">Teaches</div>
            <div className="flex flex-wrap gap-4 text-xs font-medium text-ink">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={teachesCar}
                  onChange={(e) => setTeachesCar(e.target.checked)}
                  className="accent-primary"
                />
                Car
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={teachesTwoWheeler}
                  onChange={(e) => setTeachesTwoWheeler(e.target.checked)}
                  className="accent-primary"
                />
                Two-wheeler
              </label>
            </div>
          </div>

          <div className="rounded-[12px] border border-line bg-cream/40 p-3 space-y-2">
            <div className="text-xs font-medium text-ink-muted">Portal login (optional)</div>
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="instructor@firstgear.in"
                className="w-full rounded-[12px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
              />
              <input
                type="password"
                minLength={email.trim() ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password (min 8 chars)"
                className="w-full rounded-[12px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
              />
            </div>
          </div>

          <ErrorBox error={error} />

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-[12px] border border-line bg-cream px-4 py-2 text-xs font-medium text-ink hover:bg-cream-dark"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy || teaches.length === 0}
              className="rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
            >
              {busy ? "Adding…" : "Add instructor"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
