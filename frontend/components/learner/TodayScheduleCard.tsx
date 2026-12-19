"use client";

import Link from "next/link";
import type { Lesson, Vehicle } from "@/lib/types";
import { CalendarIcon, ClockIcon, PinIcon, SteeringIcon } from "./icons";
import { ACTIVITY, chipDate, istDayOf, timeRange12 } from "./schedule";
import { VehicleShowroom, type ShowroomSlide } from "./VehicleShowroom";

/** Where the lesson starts, from the lesson record only (no invented addresses). */
function lessonLocation(l: Lesson): { primary: string; secondary: string } {
  if (l.pickup) return { primary: l.pickup_address ?? "Pickup address", secondary: "Home pickup" };
  if (l.lesson_type === "theory") return { primary: "Driving school", secondary: "Theory classroom" };
  if (l.lesson_type === "simulator") return { primary: "Driving school", secondary: "Simulator room" };
  if (l.lesson_type === "driving_test") return { primary: "RTO test track", secondary: "Report with your instructor" };
  return { primary: "Driving school", secondary: "Start and finish at the school" };
}

function statusLabel(l: Lesson, nextLessonId: string | null) {
  if (l.id === nextLessonId) return "Next lesson";
  if (l.status === "completed") return "Completed lesson";
  if (l.status === "no_show") return "Missed lesson";
  return new Date(l.ends_at) < new Date() ? "Finished lesson" : "Upcoming lesson";
}

export function TodayScheduleCard({
  title,
  lessons,
  vehicles,
  index,
  onIndex,
  nextLessonId,
  loading,
  emptyDayNote,
}: {
  title: string;
  /** every lesson the showroom can slide through, in time order */
  lessons: Lesson[];
  vehicles: Record<string, Vehicle>;
  index: number;
  onIndex: (i: number) => void;
  nextLessonId: string | null;
  loading: boolean;
  /** set when the learner picked a calendar day that has nothing booked */
  emptyDayNote: string | null;
}) {
  const lesson = lessons[index] ?? null;

  const slides: ShowroomSlide[] = lessons.map((l) => ({
    key: l.id,
    makeModel: l.vehicle ? vehicles[l.vehicle.id]?.make_model ?? null : null,
    registration: l.vehicle?.registration_number ?? null,
    vehicleType: l.vehicle?.vehicle_type ?? null,
    activity: ACTIVITY[l.lesson_type].label,
    when: `${chipDate(istDayOf(l.starts_at))} · ${timeRange12(l.starts_at, l.ends_at)}`,
  }));

  return (
    <section aria-labelledby="schedule-heading" className="ln-card min-w-0 rounded-[32px] p-5 sm:p-7">
      <div className="flex items-center gap-4">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-[16px] bg-onyx text-white shadow-[0_10px_22px_-12px_rgb(18_18_20/0.7)] sm:h-14 sm:w-14">
          <CalendarIcon className="h-6 w-6 sm:h-7 sm:w-7" />
        </span>
        <h2 id="schedule-heading" className="min-w-0 flex-1 text-[24px] font-semibold tracking-tight text-slate-900 sm:text-[32px]">
          <span key={title} className="sr-title-in inline-block">
            {title}
          </span>
        </h2>
        {lesson && (
          <span key={`chip-${lesson.id}`} className={`sr-title-in hidden rounded-full px-3 py-1 text-xs font-semibold sm:inline ${ACTIVITY[lesson.lesson_type].chip}`}>
            {ACTIVITY[lesson.lesson_type].label}
          </span>
        )}
      </div>

      {emptyDayNote && (
        <p className="sr-title-in mt-3 rounded-[14px] bg-mist px-4 py-2.5 text-sm text-slate-600">
          {emptyDayNote}{" "}
          <Link href="/book" className="font-semibold text-racing hover:underline">
            Book lesson →
          </Link>
        </p>
      )}

      <div className="mt-5">
        {loading && lessons.length === 0 ? (
          <div className="sr-stage h-[320px] animate-pulse rounded-[26px] sm:h-[340px] lg:h-[380px]" />
        ) : lessons.length === 0 ? (
          <div className="sr-stage grid h-[320px] place-items-center rounded-[26px] p-6 text-center sm:h-[340px] lg:h-[380px]">
            <div>
              <p className="text-lg font-semibold text-slate-900">No lessons booked yet</p>
              <p className="mt-1 text-sm text-slate-500">Your car and instructor will appear here once you book.</p>
              <Link
                href="/book"
                className="mt-4 inline-flex ln-red rounded-full px-6 py-2.5 text-sm font-semibold"
              >
                Book lesson
              </Link>
            </div>
          </div>
        ) : (
          <VehicleShowroom slides={slides} index={index} onIndex={onIndex} />
        )}
      </div>

      {lesson && (
        <div className="ln-inset mt-5 grid overflow-hidden rounded-[26px] sm:grid-cols-[1.3fr_1fr_1fr]">
          <InfoCell key={`t-${lesson.id}`} icon={<ClockIcon className="h-7 w-7" />} label={statusLabel(lesson, nextLessonId)} delay={0} dark>
            <div className="whitespace-nowrap text-[19px] font-semibold tabular-nums tracking-tight text-white lg:text-[20px]">
              {timeRange12(lesson.starts_at, lesson.ends_at)}
            </div>
            <span className="mt-2 inline-flex rounded-full bg-racing px-3 py-1 text-sm font-medium text-white shadow-[0_8px_18px_-8px_rgb(232_38_47/0.9)]">
              {chipDate(istDayOf(lesson.starts_at))}
            </span>
          </InfoCell>
          <InfoCell key={`l-${lesson.id}`} icon={<PinIcon className="h-7 w-7" />} label="Location" delay={70} divided>
            <div className="break-words text-[19px] font-semibold tracking-tight text-slate-900">{lessonLocation(lesson).primary}</div>
            <div className="mt-1 text-sm text-slate-500">{lessonLocation(lesson).secondary}</div>
          </InfoCell>
          <InfoCell key={`i-${lesson.id}`} icon={<SteeringIcon className="h-7 w-7" />} label="Instructor" delay={140} divided>
            <div className="text-[19px] font-semibold tracking-tight text-slate-900">{lesson.instructor.name}</div>
            <div className="mt-1 text-sm text-slate-500">
              {lesson.vehicle ? `${lesson.vehicle.registration_number}` : "Classroom session"}
            </div>
          </InfoCell>
        </div>
      )}
    </section>
  );
}

function InfoCell({
  icon,
  label,
  children,
  delay,
  divided,
  dark,
}: {
  icon: React.ReactNode;
  label: string;
  children: React.ReactNode;
  delay: number;
  divided?: boolean;
  dark?: boolean;
}) {
  return (
    <div
      className={`ln-slide-in flex gap-4 px-5 py-5 sm:px-6 ${dark ? "ln-dark" : ""} ${divided ? "border-t border-neutral-100 sm:border-l sm:border-t-0" : ""}`}
      style={{ animationDelay: `${delay + 250}ms` }}
    >
      <span className={`mt-0.5 shrink-0 ${dark ? "text-[#ff5a60]" : "text-racing"}`}>{icon}</span>
      <div className="min-w-0">
        <div className={`text-[15px] ${dark ? "text-white/60" : "text-slate-500"}`}>{label}</div>
        <div className="mt-0.5">{children}</div>
      </div>
    </div>
  );
}
