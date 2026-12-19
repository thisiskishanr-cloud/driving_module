// The API stores and returns UTC; everything the user sees is IST.
export const TZ = "Asia/Kolkata";

const timeFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false });
const dateFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, weekday: "short", day: "numeric", month: "short", year: "numeric" });
const partsFmt = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

export const istTime = (iso: string) => timeFmt.format(new Date(iso));
export const istDate = (iso: string) => dateFmt.format(new Date(iso));

/** Minutes since IST midnight for an ISO instant. */
export function istMinutes(iso: string): number {
  const p = Object.fromEntries(partsFmt.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return Number(p.hour) * 60 + Number(p.minute);
}

/** Today's date in IST as YYYY-MM-DD (from the browser clock; display only, never sent as "now"). */
export function istToday(offsetDays = 0): string {
  const p = Object.fromEntries(partsFmt.formatToParts(new Date(Date.now() + offsetDays * 86400000)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}`;
}

export function shiftDate(ymd: string, days: number): string {
  const d = new Date(`${ymd}T12:00:00+05:30`);
  d.setUTCDate(d.getUTCDate() + days);
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);
}

export function humanDuration(seconds: number): string {
  if (seconds <= 0) return "started";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return [d && `${d}d`, h && `${h}h`, `${m}m`].filter(Boolean).join(" ");
}
