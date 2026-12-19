import { TZ, shiftDate } from "@/lib/time";
import type { LessonType } from "@/lib/types";

/** Calendar colour coding (kept as requested: blue = driving, green = theory, orange = practical). */
export const ACTIVITY: Record<LessonType, { label: string; dot: string; chip: string }> = {
  on_road: { label: "Driving lesson", dot: "bg-blue-600", chip: "bg-blue-50 text-blue-700" },
  theory: { label: "Theory class", dot: "bg-emerald-500", chip: "bg-emerald-50 text-emerald-700" },
  driving_test: { label: "Practical driving test", dot: "bg-amber-500", chip: "bg-amber-50 text-amber-700" },
  simulator: { label: "Simulator session", dot: "bg-violet-500", chip: "bg-violet-50 text-violet-700" },
};

const noon = (ymd: string) => new Date(`${ymd}T12:00:00+05:30`);
const time12Fmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, hour: "numeric", minute: "2-digit", hour12: true });
const shortWeekdayFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, weekday: "short" });
const dayMonthFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short" });
const ymdFmt = new Intl.DateTimeFormat("en-CA", { timeZone: TZ });

export const time12 = (iso: string) => time12Fmt.format(new Date(iso)).toUpperCase().replace(/\s/g, " ");
export const timeRange12 = (a: string, b: string) => `${time12(a)} – ${time12(b)}`;
export const shortWeekday = (ymd: string) => shortWeekdayFmt.format(noon(ymd));
export const dayMonth = (ymd: string) => dayMonthFmt.format(noon(ymd));
export const chipDate = (ymd: string) => `${shortWeekday(ymd)}, ${dayMonth(ymd)}`;
export const istDayOf = (iso: string) => ymdFmt.format(new Date(iso));

/** Monday (IST) of the week containing `ymd`. */
export function mondayOf(ymd: string): string {
  const dow = noon(ymd).getUTCDay(); // noon IST is the same calendar day in UTC
  return shiftDate(ymd, -((dow + 6) % 7));
}
