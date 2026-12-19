"use client";

import type { Lesson, Vehicle } from "@/lib/types";
import { CalendarIcon, ChevronIcon } from "./icons";
import { ACTIVITY, dayMonth, shortWeekday, timeRange12 } from "./schedule";

/**
 * One page per week (Mon–Sun). Arrows and dots slide the pages sideways; clicking a day
 * shows it in the Today's Schedule card.
 */
export function CalendarCard({
  weeks,
  byDay,
  vehicles,
  today,
  selectedDay,
  onSelectDay,
  page,
  onPage,
  loading,
}: {
  weeks: string[][];
  byDay: Record<string, Lesson[]>;
  vehicles: Record<string, Vehicle>;
  today: string;
  selectedDay: string;
  onSelectDay: (day: string) => void;
  page: number;
  onPage: (page: number) => void;
  loading: boolean;
}) {
  return (
    <section aria-labelledby="calendar-heading" className="ln-card flex flex-col rounded-[32px] p-5 sm:p-6">
      <div className="flex items-center gap-3">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-[16px] bg-onyx text-white shadow-[0_10px_22px_-12px_rgb(18_18_20/0.7)]">
          <CalendarIcon className="h-6 w-6" />
        </span>
        <h2 id="calendar-heading" className="flex-1 text-[22px] font-semibold tracking-tight text-slate-900 sm:text-[26px]">
          Calendar
        </h2>
        <div className="flex gap-2">
          <RoundArrow dir="left" label="Previous week" disabled={page === 0} onClick={() => onPage(page - 1)} />
          <RoundArrow dir="right" label="Next week" disabled={page === weeks.length - 1} onClick={() => onPage(page + 1)} />
        </div>
      </div>

      <p className="mt-2 pl-[60px] text-xs font-medium text-slate-500" aria-live="polite">
        {weeks[page] && `${dayMonth(weeks[page][0])} – ${dayMonth(weeks[page][6])}`}
      </p>

      <div className="relative mt-4 overflow-hidden">
        <div className="vs-track flex" style={{ transform: `translate3d(${-page * 100}%,0,0)` }}>
          {weeks.map((week, wi) => (
            <ul key={week[0]} className="w-full shrink-0 space-y-2 px-0.5" aria-hidden={wi !== page} inert={wi !== page}>
              {week.map((day) => (
                <DayRow
                  key={day}
                  day={day}
                  lessons={byDay[day] ?? []}
                  vehicles={vehicles}
                  isToday={day === today}
                  isPast={day < today}
                  selected={day === selectedDay}
                  loading={loading}
                  onSelect={() => onSelectDay(day)}
                />
              ))}
            </ul>
          ))}
        </div>
      </div>

      <div className="mt-5 flex justify-center gap-2.5" role="group" aria-label="Choose week">
        {weeks.map((w, i) => (
          <button
            key={w[0]}
            type="button"
            onClick={() => onPage(i)}
            aria-label={`Week of ${dayMonth(w[0])}`}
            aria-current={i === page ? "true" : undefined}
            className={`h-3 rounded-full transition-all duration-500 ${
              i === page ? "w-7 bg-racing" : "w-3 bg-neutral-300 hover:bg-neutral-400"
            }`}
          />
        ))}
      </div>
    </section>
  );
}

function DayRow({
  day,
  lessons,
  vehicles,
  isToday,
  isPast,
  selected,
  loading,
  onSelect,
}: {
  day: string;
  lessons: Lesson[];
  vehicles: Record<string, Vehicle>;
  isToday: boolean;
  isPast: boolean;
  selected: boolean;
  loading: boolean;
  onSelect: () => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={`group relative flex w-full items-center gap-4 rounded-[22px] px-4 py-3.5 text-left transition-all duration-300 ${
          selected
            ? "ln-day-on bg-mist shadow-[0_10px_24px_-16px_rgb(18_18_20/0.45)]"
            : "hover:translate-x-0.5 hover:bg-mist/70"
        } ${isPast && !selected ? "opacity-60" : ""}`}
      >
        <div className="w-[62px] shrink-0">
          <div className="text-[20px] font-semibold leading-tight text-slate-900">{shortWeekday(day)}</div>
          <div className="text-[15px] text-slate-500">{isToday ? "Today" : dayMonth(day)}</div>
        </div>
        <div className="min-h-[44px] min-w-0 flex-1 space-y-1.5 border-l border-neutral-200 pl-4">
          {loading && lessons.length === 0 ? (
            <div className="h-4 w-32 animate-pulse rounded bg-slate-100" />
          ) : lessons.length === 0 ? (
            <div className="flex h-full min-h-[44px] items-center text-sm text-slate-400">No activities</div>
          ) : (
            lessons.map((l) => {
              const a = ACTIVITY[l.lesson_type];
              const model = l.vehicle ? vehicles[l.vehicle.id]?.make_model ?? l.vehicle.registration_number : null;
              const headline =
                l.lesson_type === "driving_test"
                  ? `RTO Test · ${model ?? l.instructor.name}`
                  : model
                    ? `${model} · ${l.instructor.name}`
                    : `${a.label} · ${l.instructor.name}`;
              const subline = [
                timeRange12(l.starts_at, l.ends_at),
                l.vehicle?.registration_number,
                l.pickup ? "Pickup" : null,
              ]
                .filter(Boolean)
                .join(" · ");
              return (
                <div key={l.id} className="min-w-0">
                  <div className="flex items-center gap-2.5">
                    <span aria-hidden="true" className={`h-3 w-3 shrink-0 rounded-full ${a.dot}`} />
                    <span className="truncate text-[15px] font-medium text-slate-900">{headline}</span>
                    {l.status === "completed" && (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-700">Done</span>
                    )}
                    {l.is_extra && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-amber-800">Extra</span>
                    )}
                  </div>
                  <div className="truncate pl-[22px] text-[13px] tabular-nums text-slate-500">{subline}</div>
                </div>
              );
            })
          )}
        </div>
        <ChevronIcon className="h-5 w-5 shrink-0 text-slate-400 transition-transform duration-300 group-hover:translate-x-1 group-hover:text-racing" />
      </button>
    </li>
  );
}

export function RoundArrow({
  dir,
  label,
  disabled,
  onClick,
}: {
  dir: "left" | "right";
  label: string;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      className="grid h-11 w-11 place-items-center rounded-full bg-mist text-onyx transition-all duration-300 hover:bg-onyx hover:text-white active:scale-95 disabled:opacity-40 disabled:hover:bg-mist disabled:hover:text-onyx"
    >
      <ChevronIcon dir={dir} className="h-5 w-5" />
    </button>
  );
}
