"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { CalendarCard } from "@/components/learner/CalendarCard";
import { chipDate, istDayOf, mondayOf } from "@/components/learner/schedule";
import { TodayScheduleCard } from "@/components/learner/TodayScheduleCard";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { istToday, shiftDate } from "@/lib/time";
import type { Lesson, Vehicle } from "@/lib/types";

/** Weeks the calendar pages through: this week plus the next three. */
const WEEKS = 4;

export default function LearnerHomePage() {
  const { me } = useAuth();
  const today = istToday();
  const firstMonday = mondayOf(today);
  const rangeEnd = shiftDate(firstMonday, WEEKS * 7 - 1);

  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [vehicles, setVehicles] = useState<Record<string, Vehicle>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [page, setPage] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // Existing endpoints; the backend already limits learners to their own lessons.
      const [ls, vs] = await Promise.all([
        api<Lesson[]>("/lessons", { query: { from: firstMonday, to: rangeEnd } }),
        api<Vehicle[]>("/vehicles", { query: { include_inactive: true } }),
      ]);
      setLessons(ls.filter((l) => l.status !== "cancelled"));
      setVehicles(Object.fromEntries(vs.map((v) => [v.id, v])));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [firstMonday, rangeEnd]);

  useEffect(() => {
    if (me?.role === "learner") load();
  }, [me, load]);

  const weeks = useMemo(
    () => Array.from({ length: WEEKS }, (_, w) => Array.from({ length: 7 }, (_, d) => shiftDate(firstMonday, w * 7 + d))),
    [firstMonday],
  );

  const byDay = useMemo(() => {
    const m: Record<string, Lesson[]> = {};
    for (const l of [...lessons].sort((a, b) => a.starts_at.localeCompare(b.starts_at))) (m[istDayOf(l.starts_at)] ??= []).push(l);
    return m;
  }, [lessons]);

  const nextLesson = useMemo(() => {
    const now = Date.now();
    return (
      [...lessons]
        .filter((l) => l.status === "scheduled" && new Date(l.ends_at).getTime() > now)
        .sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0] ?? null
    );
  }, [lessons]);

  // The showroom slides through every lesson in the window, in time order.
  const ordered = useMemo(() => [...lessons].sort((a, b) => a.starts_at.localeCompare(b.starts_at)), [lessons]);

  // Open on today's first lesson, else the next lesson, else the first in the window.
  const initialSlide = useMemo(() => {
    const todays = ordered.findIndex((l) => istDayOf(l.starts_at) === today);
    if (todays >= 0) return todays;
    const next = ordered.findIndex((l) => l.id === nextLesson?.id);
    return next >= 0 ? next : 0;
  }, [ordered, nextLesson, today]);

  const [slideChosen, setSlideChosen] = useState<number | null>(null);
  const slideIndex = Math.min(slideChosen ?? initialSlide, Math.max(0, ordered.length - 1));
  const active = ordered[slideIndex] ?? null;

  // The calendar highlights the active car's day, or a picked day with nothing booked.
  const day = selectedDay ?? (active ? istDayOf(active.starts_at) : today);

  function chooseSlide(i: number) {
    setSlideChosen(i);
    setSelectedDay(null);
  }

  function chooseDay(d: string) {
    const i = ordered.findIndex((l) => istDayOf(l.starts_at) === d);
    if (i >= 0) {
      setSlideChosen(i);
      setSelectedDay(null);
    } else {
      setSelectedDay(d);
    }
  }

  // Keep the calendar page on the week of the highlighted day.
  useEffect(() => {
    const w = weeks.findIndex((wk) => wk.includes(day));
    if (w >= 0) setPage(w);
  }, [day, weeks]);

  if (!me) return null;
  if (me.role !== "learner") {
    return (
      <div className="rounded-[20px] border border-line bg-card p-6 text-sm text-ink-muted">
        This page is the learner dashboard. Staff can use the{" "}
        <Link className="font-semibold text-primary underline" href="/timetable">
          timetable
        </Link>
        .
      </div>
    );
  }

  const titleDay = active && !selectedDay ? istDayOf(active.starts_at) : day;
  const title =
    titleDay === today
      ? "Today’s Schedule"
      : titleDay === shiftDate(today, 1)
        ? "Tomorrow’s Schedule"
        : `Schedule · ${chipDate(titleDay)}`;
  const emptyDayNote = selectedDay ? `Nothing booked on ${chipDate(selectedDay)}.` : null;

  return (
    <div className="space-y-5">
      <h1 className="sr-only">Learner dashboard</h1>
      <ErrorBox error={error} />

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,65fr)_minmax(0,35fr)] lg:gap-6">
        <TodayScheduleCard
          title={title}
          lessons={ordered}
          vehicles={vehicles}
          index={slideIndex}
          onIndex={chooseSlide}
          nextLessonId={nextLesson?.id ?? null}
          loading={loading}
          emptyDayNote={emptyDayNote}
        />
        <CalendarCard
          weeks={weeks}
          byDay={byDay}
          vehicles={vehicles}
          today={today}
          selectedDay={day}
          onSelectDay={chooseDay}
          page={page}
          onPage={setPage}
          loading={loading}
        />
      </div>
    </div>
  );
}
