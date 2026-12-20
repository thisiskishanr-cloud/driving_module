"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { humanDuration, istDate, istMinutes, istTime, istToday, shiftDate } from "@/lib/time";
import {
  LESSON_TYPE_LABEL,
  type Instructor,
  type Learner,
  type LearnerReport,
  type Lesson,
  type Page,
  type Readiness,
  type WaitlistEntry,
} from "@/lib/types";

const OPEN = 6 * 60;
const CLOSE = 20 * 60;
const PX_PER_MIN = 1.35;
const HOURS = Array.from({ length: (CLOSE - OPEN) / 60 + 1 }, (_, i) => OPEN / 60 + i);

const STATUS_STYLE: Record<Lesson["status"], string> = {
  scheduled: "bg-onyx text-white border-onyx",
  completed: "bg-[#E8F3EC] text-ink border-[#BBE0C8]",
  no_show: "bg-rose text-ink border-[#F5C2C7]",
  cancelled: "bg-cream-dark text-ink-muted border-line line-through",
};

function blockDot(lesson: Lesson): string {
  if (lesson.status === "no_show") return "bg-racing";
  if (lesson.status === "completed") return "bg-emerald-600";
  if (lesson.status === "cancelled") return "bg-ink-muted/40";
  if (lesson.is_extra || lesson.lesson_type !== "on_road") return "bg-amber-400";
  return "bg-[#D9383E]";
}

const toMin = (hhmmss: string) => Number(hhmmss.slice(0, 2)) * 60 + Number(hhmmss.slice(3, 5));

function getGreeting(): string {
  const mins = istMinutes(new Date().toISOString());
  const hour = Math.floor(mins / 60);
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export default function TimetablePage() {
  const { me } = useAuth();
  const [day, setDay] = useState<string>(() => istToday(1));
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [waitlist, setWaitlist] = useState<WaitlistEntry[]>([]);
  const [showCancelled, setShowCancelled] = useState(false);
  const [selected, setSelected] = useState<Lesson | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const canWaitlist = me?.role !== "instructor";
      const [ins, les, wl] = await Promise.all([
        api<Instructor[]>("/instructors"),
        api<Lesson[]>("/lessons", { query: { from: day, to: day } }),
        canWaitlist
          ? api<WaitlistEntry[]>("/fleet/waitlist", { query: { day_from: day, day_to: day } })
          : Promise.resolve([] as WaitlistEntry[]),
      ]);
      setInstructors(ins);
      setLessons(les);
      setWaitlist(wl);
      setSelected((cur) => (cur ? les.find((l) => l.id === cur.id) ?? null : null));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [day, me]);

  useEffect(() => {
    load();
  }, [load]);

  const visible = useMemo(
    () => lessons.filter((l) => showCancelled || l.status !== "cancelled"),
    [lessons, showCancelled],
  );
  const weekday = (new Date(`${day}T12:00:00+05:30`).getUTCDay() + 6) % 7; // 0 = Monday
  const columns = useMemo(() => {
    const countByIns = new Map<string, number>();
    for (const l of visible) countByIns.set(l.instructor.id, (countByIns.get(l.instructor.id) ?? 0) + 1);

    if (me?.role === "instructor" || me?.role === "learner") {
      const own = instructors.filter((i) => countByIns.has(i.id));
      return own.length ? own : instructors;
    }
    return [...instructors].sort((a, b) => {
      const ca = countByIns.get(a.id) ?? 0;
      const cb = countByIns.get(b.id) ?? 0;
      if (ca !== cb) return cb - ca;
      const aOff = a.weekly_off === weekday ? 1 : 0;
      const bOff = b.weekly_off === weekday ? 1 : 0;
      if (aOff !== bOff) return aOff - bOff;
      return a.full_name.localeCompare(b.full_name);
    });
  }, [instructors, visible, me, weekday]);

  const summary = useMemo(() => {
    const active = lessons.filter((l) => l.status !== "cancelled");
    const sorted = [...active].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
    const firstTime = sorted[0] ? istTime(sorted[0].starts_at) : null;
    const extras = active.filter((l) => l.is_extra).length;
    const noShows = active.filter((l) => l.status === "no_show").length;
    return { count: active.length, firstTime, issues: extras + noShows };
  }, [lessons]);

  const firstName = me?.full_name.split(" ")[0] ?? "there";

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="text-xs font-medium text-ink-muted">
            Daily timetable · {istDate(`${day}T12:00:00+05:30`)}
          </div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            {getGreeting()}, {firstName}
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {loading
              ? "Loading today’s schedule…"
              : summary.count === 0
                ? "No lessons scheduled for this day."
                : `${summary.count} lesson${summary.count === 1 ? "" : "s"} · First at ${summary.firstTime} IST${
                    summary.issues > 0 ? ` · ${summary.issues} flagged` : " · No issues"
                  }`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-[12px] border border-line bg-card p-1">
            <button
              type="button"
              aria-label="Previous day"
              className="rounded-[8px] px-2.5 py-1.5 text-sm font-medium text-ink hover:bg-cream"
              onClick={() => setDay(shiftDate(day, -1))}
            >
              ←
            </button>
            <input
              type="date"
              aria-label="Select timetable date"
              value={day}
              onChange={(e) => e.target.value && setDay(e.target.value)}
              className="bg-transparent px-2 py-1 text-sm font-medium text-ink focus:outline-none"
            />
            <button
              type="button"
              aria-label="Next day"
              className="rounded-[8px] px-2.5 py-1.5 text-sm font-medium text-ink hover:bg-cream"
              onClick={() => setDay(shiftDate(day, 1))}
            >
              →
            </button>
          </div>
          <button
            type="button"
            className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink transition-colors hover:bg-mist"
            onClick={() => setDay(istToday())}
          >
            Today
          </button>
          <label className="flex items-center gap-2 rounded-[12px] border border-line bg-card px-3 py-2 text-xs font-medium text-ink-muted">
            <input
              type="checkbox"
              checked={showCancelled}
              onChange={(e) => setShowCancelled(e.target.checked)}
              className="accent-primary"
            />
            Show cancelled
          </label>
          <button
            type="button"
            onClick={load}
            className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover"
          >
            {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      <ErrorBox error={error} />
      <Legend />
      <WaitlistStrip entries={waitlist} learner={me?.role === "learner"} onChanged={load} />

      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 overflow-x-auto rounded-[20px] border border-line bg-card p-3 sm:p-4">
          <div className="flex min-w-max">
            <div className="sticky left-0 z-10 w-14 shrink-0 border-r border-line bg-card">
              <div className="h-14 border-b border-line" />
              <div className="relative" style={{ height: (CLOSE - OPEN) * PX_PER_MIN }}>
                {HOURS.map((h) => (
                  <div
                    key={h}
                    className={`absolute right-2 -translate-y-1/2 text-[11px] font-medium ${
                      h === 7 ? "font-semibold text-ink" : "text-ink-muted"
                    }`}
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
                <div key={ins.id} className="w-44 min-w-[176px] flex-1 shrink-0 border-r border-line last:border-r-0">
                  <div className="h-14 border-b border-line px-3 py-2">
                    <div className="truncate text-sm font-semibold text-ink">
                      {ins.full_name} {ins.gender === "female" && <span title="Woman instructor">♀</span>}
                    </div>
                    <div className="mt-0.5 text-[11px] text-ink-muted">
                      {off ? "Weekly off" : `${ins.shift_start.slice(0, 5)}–${ins.shift_end.slice(0, 5)}`} ·{" "}
                      {ins.teaches.map((t) => (t === "car" ? "Car" : "2W")).join("/")}
                    </div>
                  </div>
                  <div className="relative bg-cream/70" style={{ height: (CLOSE - OPEN) * PX_PER_MIN }}>
                    {!off && (
                      <div
                        className="absolute inset-x-0 bg-card"
                        style={{ top: (s - OPEN) * PX_PER_MIN, height: (e - s) * PX_PER_MIN }}
                      />
                    )}
                    {/* Subtle highlight for 07:00 rush hour */}
                    <div
                      className="pointer-events-none absolute inset-x-0 bg-mist/70"
                      style={{ top: (7 * 60 - OPEN) * PX_PER_MIN, height: 60 * PX_PER_MIN }}
                    />
                    {HOURS.map((h) => (
                      <div
                        key={h}
                        className="absolute inset-x-0 border-t border-line/60"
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
        {selected && (
          <aside className="w-full shrink-0 lg:w-80">
            <LessonPanel lesson={selected} onChanged={load} onClose={() => setSelected(null)} />
          </aside>
        )}
      </div>

      {me?.role === "instructor" && <InstructorLearnerReportsSection lessons={lessons} />}
    </div>
  );
}

/** Waitlist state for the day: who is queued for which full slot, and live offers (claimable by the learner). */
function WaitlistStrip({ entries, learner, onChanged }: { entries: WaitlistEntry[]; learner: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  if (entries.length === 0) return null;
  const bySlot = new Map<string, WaitlistEntry[]>();
  for (const e of entries) bySlot.set(e.starts_at, [...(bySlot.get(e.starts_at) ?? []), e]);

  async function act(path: string, id: string) {
    setBusy(id);
    setError(null);
    try {
      await api(path, { method: "POST" });
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label="Waitlist" className="rounded-[20px] border border-line bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-semibold text-ink">
          {learner ? "Your waitlisted slots" : "Waitlist for full slots"}
        </div>
        <span className="text-[11px] text-ink-muted">A freed slot is offered to the first eligible learner in line.</span>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-3">
        {[...bySlot.entries()].map(([slot, list]) => (
          <div key={slot} className="min-w-[220px] flex-1 rounded-[16px] bg-cream/70 p-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-ink">{istTime(slot)} IST</span>
              <span className="rounded-full bg-lavender px-2 py-0.5 text-[11px] font-semibold text-ink">
                {list.length} in line
              </span>
            </div>
            <ul className="mt-2 space-y-1.5">
              {list.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-2 rounded-[12px] bg-card px-2.5 py-1.5 text-xs">
                  <span className="truncate text-ink">
                    <b>#{e.position}</b> {e.learner_name}
                    <span className="text-ink-muted"> · {LESSON_TYPE_LABEL[e.lesson_type]}</span>
                  </span>
                  {e.status === "offered" && e.offer ? (
                    learner ? (
                      <span className="flex shrink-0 gap-1">
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => act(`/fleet/waitlist/offers/${e.offer!.id}/claim`, e.id)}
                          className="rounded-[8px] bg-primary px-2 py-1 text-[11px] font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
                        >
                          Claim until {istTime(e.offer.expires_at)}
                        </button>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => act(`/fleet/waitlist/offers/${e.offer!.id}/decline`, e.id)}
                          className="rounded-[8px] border border-line px-2 py-1 text-[11px] font-semibold text-ink hover:bg-cream disabled:opacity-50"
                        >
                          Pass
                        </button>
                      </span>
                    ) : (
                      <span className="shrink-0 rounded-full bg-butter px-2 py-0.5 text-[11px] font-semibold text-ink">
                        Offered · until {istTime(e.offer.expires_at)}
                      </span>
                    )
                  ) : (
                    <span className="flex shrink-0 items-center gap-1">
                      <span className="rounded-full bg-sky px-2 py-0.5 text-[11px] font-semibold text-ink">Waiting</span>
                      {learner && (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => act(`/fleet/waitlist/${e.id}/withdraw`, e.id)}
                          className="rounded-[8px] px-1.5 py-0.5 text-[11px] text-ink-muted hover:bg-cream hover:text-ink"
                        >
                          Leave
                        </button>
                      )}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      {error ? (
        <div className="mt-2">
          <ErrorBox error={error} />
        </div>
      ) : null}
    </section>
  );
}

function Legend() {
  const items: { label: string; cls: string }[] = [
    { label: "Scheduled", cls: "bg-onyx border-transparent" },
    { label: "Extra / Classroom", cls: "bg-amber-400 border-transparent" },
    { label: "Completed", cls: "bg-emerald-600 border-transparent" },
    { label: "No-show", cls: "bg-racing border-transparent" },
    { label: "Cancelled", cls: "bg-cream-dark border-line" },
    { label: "Pickup travel buffer", cls: "buffer-stripes border-line" },
    { label: "Off shift", cls: "bg-cream/70 border-line" },
  ];
  return (
    <div className="flex flex-wrap gap-2 text-xs text-ink-muted">
      {items.map((item) => (
        <span key={item.label} className="inline-flex items-center gap-1.5 rounded-full border border-line bg-card px-2.5 py-1">
          <span className={`inline-block h-2.5 w-2.5 rounded-full border ${item.cls}`} />
          <span>{item.label}</span>
        </span>
      ))}
    </div>
  );
}

function LessonBlock({ lesson, active, onClick }: { lesson: Lesson; active: boolean; onClick: () => void }) {
  const bs = istMinutes(lesson.block_start);
  const be = istMinutes(lesson.block_end);
  const s = istMinutes(lesson.starts_at);
  const e = istMinutes(lesson.ends_at);
  const blockStyle = STATUS_STYLE[lesson.status];
  return (
    <>
      {lesson.status !== "cancelled" && bs < s && (
        <div
          className="buffer-stripes absolute inset-x-1.5 rounded-t-[10px]"
          style={{ top: (bs - OPEN) * PX_PER_MIN, height: (s - bs) * PX_PER_MIN }}
        />
      )}
      {lesson.status !== "cancelled" && be > e && (
        <div
          className="buffer-stripes absolute inset-x-1.5 rounded-b-[10px]"
          style={{ top: (e - OPEN) * PX_PER_MIN, height: (be - e) * PX_PER_MIN }}
        />
      )}
      <button
        type="button"
        onClick={onClick}
        className={`absolute inset-x-1.5 overflow-hidden rounded-[12px] border px-2.5 py-1 text-left text-xs transition-colors ${blockStyle} ${
          active ? "ring-2 ring-onyx ring-offset-1" : "hover:border-ink/30"
        }`}
        style={{ top: (s - OPEN) * PX_PER_MIN, height: Math.max((e - s) * PX_PER_MIN, 22) }}
      >
        <div className="flex items-center gap-1.5 truncate font-semibold">
          <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full ${blockDot(lesson)}`} />
          <span className="truncate">{istTime(lesson.starts_at)} {lesson.learner.name}</span>
        </div>
        <div className={`truncate text-[11px] ${lesson.status === "scheduled" ? "text-white/75" : "text-ink-muted"}`}>
          {lesson.vehicle?.registration_number ?? LESSON_TYPE_LABEL[lesson.lesson_type]}
          {lesson.vehicle && lesson.lesson_type !== "on_road" && ` · ${LESSON_TYPE_LABEL[lesson.lesson_type]}`}
          {lesson.pickup && " · pickup"}
          {lesson.is_extra && " · extra"}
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
    <div className="space-y-4 rounded-[20px] border border-line bg-card p-5 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-xs font-medium text-ink-muted">Lesson</div>
          <div className="mt-0.5 text-lg font-semibold text-ink">{lesson.learner.name}</div>
          <div className="text-xs text-ink-muted">{lesson.course.name}</div>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-[10px] p-1.5 text-ink-muted hover:bg-cream hover:text-ink"
          aria-label="Close lesson details"
        >
          ✕
        </button>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-xs">
        <dt className="font-medium text-ink-muted">When</dt>
        <dd className="font-medium text-ink">
          {istDate(lesson.starts_at)}, {istTime(lesson.starts_at)}–{istTime(lesson.ends_at)}
        </dd>
        <dt className="font-medium text-ink-muted">Instructor</dt>
        <dd className="text-ink">{lesson.instructor.name}</dd>
        <dt className="font-medium text-ink-muted">Type</dt>
        <dd className="text-ink">{LESSON_TYPE_LABEL[lesson.lesson_type]}</dd>
        <dt className="font-medium text-ink-muted">Vehicle</dt>
        <dd className="text-ink">{lesson.vehicle?.registration_number ?? "—"}</dd>
        {lesson.pickup && (
          <>
            <dt className="font-medium text-ink-muted">Pickup</dt>
            <dd className="text-ink">
              {lesson.pickup_address}
              <div className="mt-0.5 text-[11px] text-ink-muted">
                Blocked {istTime(lesson.block_start)}–{istTime(lesson.block_end)} incl. travel
              </div>
            </dd>
          </>
        )}
        <dt className="font-medium text-ink-muted">Status</dt>
        <dd>
          <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${STATUS_STYLE[lesson.status]}`}>
            {lesson.status.replace("_", "-")}
          </span>
        </dd>
        <dt className="font-medium text-ink-muted">Price</dt>
        <dd className="font-semibold text-ink">{lesson.price_display}</dd>
      </dl>
      {lesson.flags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {lesson.flags.map((f) => (
            <span key={f} className="rounded-full bg-butter px-2.5 py-0.5 text-[11px] font-semibold text-ink">
              {f}
            </span>
          ))}
        </div>
      )}
      {lesson.status === "cancelled" && (
        <p className="rounded-[12px] bg-cream p-3 text-xs text-ink-muted">
          {lesson.refunded ? "Cancelled in time — not consumed." : "Late cancellation — consumed."}
        </p>
      )}
      {cd && (
        <div className="space-y-1 rounded-[12px] bg-cream p-3 text-xs text-ink">
          <div>
            Starts in <b>{humanDuration(cd.seconds_until_start)}</b> (server time)
          </div>
          <div className="text-ink-muted">
            Free cancellation until {istDate(cd.free_cancellation_until)} {istTime(cd.free_cancellation_until)} IST
          </div>
          <div>
            Cancelling now:{" "}
            <span
              className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                cd.cancellation_outcome_now === "refund" ? "bg-mint text-ink" : "bg-rose text-ink"
              }`}
            >
              {cd.cancellation_outcome_now === "refund"
                ? "not consumed"
                : cd.cancellation_outcome_now === "consumed"
                  ? "counts as taken"
                  : "not possible"}
            </span>
          </div>
        </div>
      )}
      <ErrorBox error={error} />
      {lesson.status === "scheduled" && (
        <div className="flex flex-wrap gap-2">
          {canCancel && cd?.cancellation_outcome_now !== "not_cancellable" && (
            <button
              type="button"
              disabled={busy}
              onClick={() => act("cancel")}
              className="rounded-[12px] bg-rose px-3.5 py-2 text-xs font-semibold text-ink transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              Cancel lesson
            </button>
          )}
          {canClose && (cd?.seconds_until_start ?? 1) <= 0 && (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => act("complete")}
                className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
              >
                Mark completed
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => act("no-show")}
                className="rounded-[12px] border border-line bg-cream px-3.5 py-2 text-xs font-semibold text-ink hover:bg-cream-dark disabled:opacity-50"
              >
                No-show
              </button>
            </>
          )}
        </div>
      )}
      {role === "instructor" && (
        <div className="border-t border-line pt-3">
          <Link
            href={`/progress?learner=${lesson.learner.id}`}
            className="inline-flex w-full items-center justify-center rounded-[12px] border border-line bg-cream/60 px-3.5 py-2 text-xs font-semibold text-ink transition-colors hover:bg-cream-dark"
          >
            Add / view progress report
          </Link>
        </div>
      )}
    </div>
  );
}

function InstructorLearnerReportsSection({ lessons }: { lessons: Lesson[] }) {
  const [learners, setLearners] = useState<Learner[]>([]);
  const [learnerId, setLearnerId] = useState("");
  const [reports, setReports] = useState<LearnerReport[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<Page<Learner>>("/learners", { query: { limit: 200 } })
      .then((p) => {
        setLearners(p.items);
        setLearnerId((cur) => cur || lessons[0]?.learner.id || p.items[0]?.id || "");
      })
      .catch(setError);
  }, [lessons]);

  useEffect(() => {
    if (!learnerId) return;
    Promise.allSettled([
      api<LearnerReport[]>(`/progress/learners/${learnerId}/reports`),
      api<Readiness>(`/progress/instructor/learners/${learnerId}/readiness`),
    ]).then(([repRes, rdyRes]) => {
      if (repRes.status === "fulfilled") setReports(repRes.value);
      if (rdyRes.status === "fulfilled") setReadiness(rdyRes.value);
    });
  }, [learnerId]);

  const selectedLearner = learners.find((l) => l.id === learnerId) ?? null;

  return (
    <section className="space-y-4 rounded-[20px] bg-card p-5 shadow-soft">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Individual learner progress
          </div>
          <h2 className="mt-0.5 text-lg font-semibold text-ink">Learner Progress Reports</h2>
          <p className="text-xs text-ink-muted">
            Select an individual learner to view their readiness and add or edit a progress report.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select learner for progress report"
            value={learnerId}
            onChange={(e) => setLearnerId(e.target.value)}
            className="rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
          >
            {learners.map((l) => (
              <option key={l.id} value={l.id}>
                {l.full_name}
              </option>
            ))}
          </select>
          {learnerId && (
            <Link
              href={`/progress?learner=${learnerId}`}
              className="rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
            >
              + Add / Manage Progress Report
            </Link>
          )}
        </div>
      </div>

      <ErrorBox error={error} />

      {selectedLearner && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-line bg-cream/40 px-4 py-3 text-xs">
          <div>
            <span className="font-semibold text-ink">{selectedLearner.full_name}</span>{" "}
            <span className="text-ink-muted">· {selectedLearner.phone}</span>
          </div>
          {readiness && (
            <div className="flex items-center gap-2">
              <span className="font-semibold text-ink">Readiness: {readiness.score}/100</span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  readiness.ready_for_test ? "bg-mint text-ink" : "bg-butter text-ink"
                }`}
              >
                {readiness.ready_for_test ? "Ready for test" : "In progress"}
              </span>
            </div>
          )}
        </div>
      )}

      {reports.length === 0 ? (
        <div className="rounded-[14px] border border-dashed border-line p-4 text-center text-xs text-ink-muted">
          No progress reports added for this learner yet.
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {reports.slice(0, 4).map((r) => (
            <div key={r.id} className="rounded-[14px] border border-line bg-cream/30 p-3.5 text-xs space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-ink">
                  {r.lesson_date ? r.lesson_date : istDate(r.created_at)}
                </span>
                <div className="flex items-center gap-1.5">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      r.report_status === "submitted" ? "bg-mint text-ink" : "bg-butter text-ink"
                    }`}
                  >
                    {r.report_status === "submitted" ? "Submitted" : "Draft"}
                  </span>
                  {r.overall_rating != null && (
                    <span className="rounded-full bg-sky px-2 py-0.5 text-[11px] font-semibold text-ink">
                      {r.overall_rating}/5
                    </span>
                  )}
                </div>
              </div>
              {r.learning_progress && <div className="text-ink-muted">Progress: {r.learning_progress}</div>}
              {r.instructor_remarks && <div className="text-ink-muted line-clamp-2">{r.instructor_remarks}</div>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
