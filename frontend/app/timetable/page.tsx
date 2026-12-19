"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { humanDuration, istDate, istMinutes, istTime, istToday, shiftDate } from "@/lib/time";
import type { Instructor, Lesson } from "@/lib/types";

const OPEN = 6 * 60;
const CLOSE = 20 * 60;
const PX_PER_MIN = 1.1;
const HOURS = Array.from({ length: (CLOSE - OPEN) / 60 + 1 }, (_, i) => OPEN / 60 + i);

const STATUS_STYLE: Record<Lesson["status"], string> = {
  scheduled: "bg-brand-500 text-white border-brand-700",
  completed: "bg-emerald-500 text-white border-emerald-700",
  no_show: "bg-rose-500 text-white border-rose-700",
  cancelled: "bg-slate-200 text-slate-500 border-slate-300 line-through",
};

const toMin = (hhmmss: string) => Number(hhmmss.slice(0, 2)) * 60 + Number(hhmmss.slice(3, 5));

export default function TimetablePage() {
  const { me } = useAuth();
  const [day, setDay] = useState<string>(() => istToday(1));
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [showCancelled, setShowCancelled] = useState(false);
  const [selected, setSelected] = useState<Lesson | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ins, les] = await Promise.all([
        api<Instructor[]>("/instructors"),
        api<Lesson[]>("/lessons", { query: { from: day, to: day } }),
      ]);
      setInstructors(ins);
      setLessons(les);
      setSelected((cur) => (cur ? les.find((l) => l.id === cur.id) ?? null : null));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [day]);

  useEffect(() => {
    load();
  }, [load]);

  const visible = useMemo(
    () => lessons.filter((l) => showCancelled || l.status !== "cancelled"),
    [lessons, showCancelled],
  );
  const columns = useMemo(() => {
    if (me?.role === "instructor" || me?.role === "learner") {
      const ids = new Set(lessons.map((l) => l.instructor.id));
      const own = instructors.filter((i) => ids.has(i.id));
      return own.length ? own : instructors;
    }
    return instructors;
  }, [instructors, lessons, me]);
  const weekday = (new Date(`${day}T12:00:00+05:30`).getUTCDay() + 6) % 7; // 0 = Monday

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-4 text-xl font-semibold">Timetable</h1>
        <button className="rounded border bg-white px-2 py-1 text-sm" onClick={() => setDay(shiftDate(day, -1))}>
          ←
        </button>
        <input
          type="date"
          value={day}
          onChange={(e) => e.target.value && setDay(e.target.value)}
          className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
        />
        <button className="rounded border bg-white px-2 py-1 text-sm" onClick={() => setDay(shiftDate(day, 1))}>
          →
        </button>
        <button className="rounded border bg-white px-2 py-1 text-sm" onClick={() => setDay(istToday())}>
          Today
        </button>
        <span className="text-sm text-slate-500">{istDate(`${day}T12:00:00+05:30`)} · times in IST</span>
        <label className="ml-auto flex items-center gap-1.5 text-sm text-slate-600">
          <input type="checkbox" checked={showCancelled} onChange={(e) => setShowCancelled(e.target.checked)} />
          Show cancelled
        </label>
        <button onClick={load} className="rounded border bg-white px-2 py-1 text-sm">
          {loading ? "Loading…" : "Refresh"}
        </button>
      </div>

      <ErrorBox error={error} />
      <Legend />

      <div className="flex gap-4">
        <div className="flex-1 overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <div className="flex min-w-max">
            <div className="w-14 shrink-0 border-r border-slate-200">
              <div className="h-12 border-b border-slate-200" />
              <div className="relative" style={{ height: (CLOSE - OPEN) * PX_PER_MIN }}>
                {HOURS.map((h) => (
                  <div
                    key={h}
                    className="absolute right-1 -translate-y-1/2 text-xs text-slate-400"
                    style={{ top: (h * 60 - OPEN) * PX_PER_MIN }}
                  >
                    {String(h).padStart(2, "0")}:00
                  </div>
                ))}
              </div>
            </div>
            {columns.map((ins) => {
              const off = ins.weekly_off === weekday;
              const s = Math.max(toMin(ins.shift_start), OPEN);
              const e = Math.min(toMin(ins.shift_end), CLOSE);
              return (
                <div key={ins.id} className="w-44 shrink-0 border-r border-slate-200 last:border-r-0">
                  <div className="h-12 border-b border-slate-200 px-2 py-1">
                    <div className="truncate text-sm font-medium">
                      {ins.full_name} {ins.gender === "female" && <span title="Woman instructor">♀</span>}
                    </div>
                    <div className="text-xs text-slate-500">
                      {off ? "Weekly off" : `${ins.shift_start.slice(0, 5)}–${ins.shift_end.slice(0, 5)}`} ·{" "}
                      {ins.teaches.map((t) => (t === "car" ? "Car" : "2W")).join("/")}
                    </div>
                  </div>
                  <div className="relative bg-slate-100" style={{ height: (CLOSE - OPEN) * PX_PER_MIN }}>
                    {!off && (
                      <div
                        className="absolute inset-x-0 bg-white"
                        style={{ top: (s - OPEN) * PX_PER_MIN, height: (e - s) * PX_PER_MIN }}
                      />
                    )}
                    {HOURS.map((h) => (
                      <div
                        key={h}
                        className="absolute inset-x-0 border-t border-slate-100"
                        style={{ top: (h * 60 - OPEN) * PX_PER_MIN }}
                      />
                    ))}
                    {visible
                      .filter((l) => l.instructor.id === ins.id)
                      .map((l) => (
                        <LessonBlock key={l.id} lesson={l} active={selected?.id === l.id} onClick={() => setSelected(l)} />
                      ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
        <aside className="w-80 shrink-0">
          {selected ? (
            <LessonPanel lesson={selected} onChanged={load} onClose={() => setSelected(null)} />
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">
              {visible.length} lesson{visible.length === 1 ? "" : "s"} on this day. Select one for details.
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-4 text-xs text-slate-600">
      {(["scheduled", "completed", "no_show", "cancelled"] as const).map((s) => (
        <span key={s} className="flex items-center gap-1">
          <span className={`inline-block h-3 w-3 rounded border ${STATUS_STYLE[s]}`} /> {s.replace("_", "-")}
        </span>
      ))}
      <span className="flex items-center gap-1">
        <span className="buffer-stripes inline-block h-3 w-3 rounded border border-slate-300" /> pickup travel buffer
      </span>
      <span className="flex items-center gap-1">
        <span className="inline-block h-3 w-3 rounded border border-slate-300 bg-slate-100" /> off shift
      </span>
    </div>
  );
}

function LessonBlock({ lesson, active, onClick }: { lesson: Lesson; active: boolean; onClick: () => void }) {
  const bs = istMinutes(lesson.block_start);
  const be = istMinutes(lesson.block_end);
  const s = istMinutes(lesson.starts_at);
  const e = istMinutes(lesson.ends_at);
  return (
    <>
      {lesson.status !== "cancelled" && bs < s && (
        <div className="buffer-stripes absolute inset-x-1 rounded-t" style={{ top: (bs - OPEN) * PX_PER_MIN, height: (s - bs) * PX_PER_MIN }} />
      )}
      {lesson.status !== "cancelled" && be > e && (
        <div className="buffer-stripes absolute inset-x-1 rounded-b" style={{ top: (e - OPEN) * PX_PER_MIN, height: (be - e) * PX_PER_MIN }} />
      )}
      <button
        onClick={onClick}
        className={`absolute inset-x-1 overflow-hidden rounded border px-1.5 py-0.5 text-left text-xs shadow-sm ${STATUS_STYLE[lesson.status]} ${
          active ? "ring-2 ring-amber-400" : ""
        }`}
        style={{ top: (s - OPEN) * PX_PER_MIN, height: Math.max((e - s) * PX_PER_MIN, 18) }}
      >
        <div className="truncate font-semibold">
          {istTime(lesson.starts_at)} {lesson.learner.name}
        </div>
        <div className="truncate opacity-90">
          {lesson.vehicle.registration_number}
          {lesson.pickup && " · pickup"}
          {lesson.is_extra && " · EXTRA"}
        </div>
      </button>
    </>
  );
}

function LessonPanel({ lesson, onChanged, onClose }: { lesson: Lesson; onChanged: () => void; onClose: () => void }) {
  const { me } = useAuth();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const role = me?.role;
  const canCancel = role === "owner" || role === "office" || role === "learner";
  const canClose = role === "owner" || role === "office" || role === "instructor";
  const cd = lesson.countdown;

  async function act(path: string, body: object = {}) {
    setBusy(true);
    setError(null);
    try {
      await api(`/lessons/${lesson.id}/${path}`, { method: "POST", body });
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-sm">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-base font-semibold">{lesson.learner.name}</div>
          <div className="text-slate-500">{lesson.course.name}</div>
        </div>
        <button onClick={onClose} className="text-slate-400 hover:text-slate-600" aria-label="Close">
          ✕
        </button>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        <dt className="text-slate-500">When</dt>
        <dd>
          {istDate(lesson.starts_at)}, {istTime(lesson.starts_at)}–{istTime(lesson.ends_at)}
        </dd>
        <dt className="text-slate-500">Instructor</dt>
        <dd>{lesson.instructor.name}</dd>
        <dt className="text-slate-500">Vehicle</dt>
        <dd>{lesson.vehicle.registration_number}</dd>
        {lesson.pickup && (
          <>
            <dt className="text-slate-500">Pickup</dt>
            <dd>
              {lesson.pickup_address}
              <div className="text-xs text-slate-500">
                Blocked {istTime(lesson.block_start)}–{istTime(lesson.block_end)} incl. travel
              </div>
            </dd>
          </>
        )}
        <dt className="text-slate-500">Status</dt>
        <dd className="font-medium">{lesson.status.replace("_", "-")}</dd>
        <dt className="text-slate-500">Price</dt>
        <dd>{lesson.price_display}</dd>
      </dl>
      {lesson.flags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {lesson.flags.map((f) => (
            <span key={f} className="rounded bg-amber-100 px-1.5 py-0.5 text-xs font-semibold text-amber-800">
              {f}
            </span>
          ))}
        </div>
      )}
      {lesson.status === "cancelled" && (
        <p className="text-slate-600">{lesson.refunded ? "Cancelled in time — not consumed." : "Late cancellation — consumed."}</p>
      )}
      {cd && (
        <div className="rounded-md bg-slate-50 p-2 text-xs">
          <div>
            Starts in <b>{humanDuration(cd.seconds_until_start)}</b> (server time)
          </div>
          <div>
            Free cancellation until {istDate(cd.free_cancellation_until)} {istTime(cd.free_cancellation_until)} IST
          </div>
          <div>
            Cancelling now:{" "}
            <b className={cd.cancellation_outcome_now === "refund" ? "text-emerald-700" : "text-rose-700"}>
              {cd.cancellation_outcome_now === "refund"
                ? "not consumed"
                : cd.cancellation_outcome_now === "consumed"
                  ? "counts as taken"
                  : "not possible"}
            </b>
          </div>
        </div>
      )}
      <ErrorBox error={error} />
      {lesson.status === "scheduled" && (
        <div className="flex flex-wrap gap-2">
          {canCancel && cd?.cancellation_outcome_now !== "not_cancellable" && (
            <button disabled={busy} onClick={() => act("cancel")} className="rounded-md border border-rose-300 px-3 py-1.5 text-rose-700 hover:bg-rose-50">
              Cancel lesson
            </button>
          )}
          {canClose && (cd?.seconds_until_start ?? 1) <= 0 && (
            <>
              <button disabled={busy} onClick={() => act("complete")} className="rounded-md bg-emerald-600 px-3 py-1.5 text-white hover:bg-emerald-700">
                Mark completed
              </button>
              <button disabled={busy} onClick={() => act("no-show")} className="rounded-md border border-slate-300 px-3 py-1.5 hover:bg-slate-50">
                No-show
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
