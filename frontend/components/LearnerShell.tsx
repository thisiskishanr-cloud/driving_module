"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { istDate, istTime, istToday, shiftDate, TZ } from "@/lib/time";
import { LESSON_TYPE_LABEL, type Lesson, type LicenceCase, type Me } from "@/lib/types";
import { BrandMark } from "./BrandMark";

interface NavItem { href: string; label: string }

const BLUE = "#2E4BFF";
const istYmd = (iso: string) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));
const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");
const AVATAR_BG = ["bg-[#F58FB1]", "bg-[#3D5AFE]", "bg-[#F5A623]"];
const TYPE_TITLE: Record<string, string> = { on_road: "Driving", theory: "Theory class", simulator: "Simulator", driving_test: "RTO test" };

function Icon({ d, className = "h-[18px] w-[18px]" }: { d: React.ReactNode; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className}>{d}</svg>
  );
}
const NAV_ICON: Record<string, React.ReactNode> = {
  "/progress": (<><circle cx="12" cy="8" r="3.5" /><path d="M5 20c1.2-3.2 3.8-4.8 7-4.8s5.8 1.6 7 4.8" /></>),
  "/timetable": (<><rect x="3" y="5" width="18" height="16" rx="3" /><path d="M3 10h18M8 3v4M16 3v4" /></>),
  "/licence": (<><rect x="3" y="5" width="18" height="14" rx="3" /><circle cx="9" cy="11" r="2" /><path d="M5.5 17c.7-1.6 2-2.4 3.5-2.4s2.8.8 3.5 2.4M15 9h4M15 13h4" /></>),
  "/money": (<><rect x="3" y="6" width="18" height="13" rx="3" /><path d="M3 10h18M7 15h4" /></>),
  "/book": (<><circle cx="12" cy="12" r="9" /><path d="M12 8v8M8 12h8" /></>),
};

function ClipboardArt() {
  return (
    <svg viewBox="0 0 120 110" className="h-28 w-28" fill="none" aria-hidden="true">
      <rect x="28" y="14" width="58" height="78" rx="7" stroke="#243B4A" strokeWidth="2.4" fill="none" />
      <path d="M28 30h58M44 14v-4a6 6 0 0 1 12 0v4M62 14v-4a6 6 0 0 1 12 0v4" stroke="#243B4A" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M40 46h34M40 58h26M40 70h18" stroke="#243B4A" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="88" cy="82" r="17" fill="#F6C6D3" />
      <path d="M88 72v10l7 5" stroke="#243B4A" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
function ChartArt() {
  return (
    <svg viewBox="0 0 120 110" className="h-28 w-28" fill="none" aria-hidden="true">
      <path d="M24 12v78h78" stroke="#243B4A" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M34 76l18-22 14 10 24-32" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M78 32h12v12" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
function CardArt() {
  return (
    <svg viewBox="0 0 120 110" className="h-28 w-28" fill="none" aria-hidden="true">
      <rect x="16" y="30" width="76" height="50" rx="9" transform="rotate(-8 54 55)" fill="#DCE6FF" />
      <path d="M28 52h34M28 64h22" stroke="#8FA6E8" strokeWidth="3" strokeLinecap="round" />
      <circle cx="90" cy="82" r="16" fill="#F58FB1" />
      <path d="M83 82l5 5 9-10" stroke="#fff" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
function InstructorArt() {
  return (
    <svg viewBox="0 0 260 190" className="mx-auto w-full max-w-[260px]" fill="none" aria-hidden="true">
      <circle cx="42" cy="34" r="13" fill="#EEF3FF" /><path d="M42 28v6l4 3" stroke={BLUE} strokeWidth="2" strokeLinecap="round" />
      <circle cx="228" cy="22" r="13" fill="#FDEEF3" /><path d="M223 22h10M228 17v10" stroke="#F58FB1" strokeWidth="2" strokeLinecap="round" />
      <path d="M52 74v14M45 81h14M238 140v12M232 146h12" stroke="#F58FB1" strokeWidth="2.4" strokeLinecap="round" />
      {/* car */}
      <path d="M18 138c2-14 12-20 26-22l14-16c3-4 8-6 13-6h34c6 0 11 3 15 8l10 14c14 2 24 8 26 22" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M14 138h146M58 116l10-14M104 116l-8-14" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" />
      <rect x="76" y="126" width="22" height="9" rx="4.5" fill="#F6C6D3" />
      <circle cx="46" cy="142" r="11" stroke="#243B4A" strokeWidth="2.6" fill="#fff" /><circle cx="46" cy="142" r="4" fill="#243B4A" />
      <circle cx="128" cy="142" r="11" stroke="#243B4A" strokeWidth="2.6" fill="#fff" /><circle cx="128" cy="142" r="4" fill="#243B4A" />
      {/* instructor */}
      <path d="M196 44c-12 0-19 10-18 24l2 30M196 44c12 0 19 10 18 24l-2 30" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="196" cy="58" r="15" stroke="#243B4A" strokeWidth="2.6" fill="#fff" />
      <path d="M182 54c3-9 9-13 14-13s11 4 14 13c-5-4-9-6-14-6s-9 2-14 6Z" fill="#243B4A" />
      <circle cx="190" cy="60" r="1.8" fill="#243B4A" /><circle cx="202" cy="60" r="1.8" fill="#243B4A" />
      <path d="M191 68c3 3 7 3 10 0" stroke="#243B4A" strokeWidth="2" strokeLinecap="round" />
      <path d="M180 98c0-10 7-16 16-16s16 6 16 16l3 34M180 98l-4 34M188 132l-2 34M204 132l3 34" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" />
      <rect x="182" y="102" width="28" height="34" rx="4" fill="#FDEEF3" stroke="#F58FB1" strokeWidth="2.2" />
      <path d="M188 112h16M188 120h12" stroke="#F58FB1" strokeWidth="2" strokeLinecap="round" />
      <path d="M178 84c-4-6-14-4-14 3 0 6 8 9 14 13 6-4 14-7 14-13 0-7-10-9-14-3Z" fill="#F58FB1" transform="translate(-8 6) scale(.72)" />
      <path d="M182 168h10M202 168h10" stroke="#243B4A" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

function MonthCalendar({ lessonDays, testDays }: { lessonDays: Set<string>; testDays: Set<string> }) {
  const today = istToday();
  const [offset, setOffset] = useState(0);
  const base = new Date(`${today.slice(0, 7)}-01T12:00:00+05:30`);
  base.setUTCMonth(base.getUTCMonth() + offset);
  const year = base.getUTCFullYear(), month = base.getUTCMonth();
  const first = new Date(Date.UTC(year, month, 1));
  const startPad = (first.getUTCDay() + 6) % 7;
  const daysInMonth = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const prevDays = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const label = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" }).format(first);
  const ymd = (y: number, m: number, d: number) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const cells: { day: number; date: string; muted: boolean }[] = [];
  for (let i = startPad - 1; i >= 0; i--) { const d = prevDays - i; const p = new Date(Date.UTC(year, month - 1, d)); cells.push({ day: d, date: ymd(p.getUTCFullYear(), p.getUTCMonth(), d), muted: true }); }
  for (let d = 1; d <= daysInMonth; d++) cells.push({ day: d, date: ymd(year, month, d), muted: false });
  let nd = 1; while (cells.length % 7 !== 0) { const n = new Date(Date.UTC(year, month + 1, nd)); cells.push({ day: nd, date: ymd(n.getUTCFullYear(), n.getUTCMonth(), nd), muted: true }); nd++; }

  return (
    <section aria-label="Calendar">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-[15px] font-semibold text-[#14181D]">
          <Icon d={<><rect x="3" y="5" width="18" height="16" rx="3" /><path d="M3 10h18M8 3v4M16 3v4" /></>} className="h-5 w-5" />
          {label}
        </h2>
        <div className="flex items-center gap-3 text-[#9AA3B2]">
          <button type="button" aria-label="Previous month" onClick={() => setOffset((v) => v - 1)} className="text-lg leading-none hover:text-[#14181D]">‹</button>
          <button type="button" aria-label="Next month" onClick={() => setOffset((v) => v + 1)} className="text-lg leading-none hover:text-[#14181D]">›</button>
        </div>
      </div>
      <div className="mt-5 grid grid-cols-7 text-center text-[11px] font-medium text-[#9AA3B2]">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <span key={d}>{d}</span>)}
      </div>
      <div className="mt-2 grid grid-cols-7 text-center text-[13px]">
        {cells.map((c, i) => {
          const isToday = c.date === today, isTest = testDays.has(c.date) && !isToday;
          return (
            <span key={`${c.date}-${i}`} className="relative flex flex-col items-center py-1">
              <span className={`flex h-8 w-8 items-center justify-center rounded-full ${isToday ? "bg-[#2E4BFF] font-semibold text-white" : isTest ? "bg-[#F6C6D3] font-medium text-[#14181D]" : c.muted ? "text-[#C3CAD6]" : "text-[#3A4353]"}`}>{c.day}</span>
              {(lessonDays.has(c.date) || testDays.has(c.date)) && (
                <span className={`absolute bottom-0 h-1 w-1 rounded-full ${testDays.has(c.date) ? "bg-[#F58FB1]" : "bg-[#2E4BFF]"}`} />
              )}
            </span>
          );
        })}
      </div>
    </section>
  );
}

export function LearnerShell({ me, navItems, pathname, logout, children }: {
  me: Me; navItems: NavItem[]; pathname: string; logout: () => void; children: React.ReactNode;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [cases, setCases] = useState<LicenceCase[]>([]);
  const isHome = pathname.startsWith("/timetable");

  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => {
    let cancelled = false;
    const from = shiftDate(istToday(), -31), to = shiftDate(istToday(), 62);
    Promise.allSettled([api<Lesson[]>("/lessons", { query: { from, to } }), api<LicenceCase[]>("/licence/me")])
      .then(([les, lic]) => {
        if (cancelled) return;
        if (les.status === "fulfilled") setLessons(les.value);
        if (lic.status === "fulfilled") setCases(lic.value);
      });
    return () => { cancelled = true; };
  }, [pathname]);

  const lessonDays = useMemo(() => new Set(lessons.filter((l) => l.status !== "cancelled").map((l) => istYmd(l.starts_at))), [lessons]);
  const testDays = useMemo(() => new Set(cases.flatMap((c) => c.attempts.map((a) => a.test_date?.slice(0, 10)).filter(Boolean) as string[])), [cases]);
  const upcoming = useMemo(() => lessons.filter((l) => l.status === "scheduled" && new Date(l.ends_at).getTime() >= Date.now()).sort((a, b) => a.starts_at.localeCompare(b.starts_at)), [lessons]);
  const schedule = useMemo(() => {
    const q = query.trim().toLowerCase();
    const rows = q ? upcoming.filter((l) => [l.course.name, l.instructor.name, TYPE_TITLE[l.lesson_type] ?? "", istDate(l.starts_at)].join(" ").toLowerCase().includes(q)) : upcoming;
    return rows.slice(0, 3);
  }, [upcoming, query]);
  const weekAgo = Date.now() - 7 * 864e5;
  const doneThisWeek = lessons.filter((l) => l.status === "completed" && new Date(l.starts_at).getTime() >= weekAgo).length;
  const testBookings = cases.reduce((n, c) => n + c.attempts.filter((a) => a.test_date).length, 0);
  const courseName = lessons[0]?.course.name ?? cases[0]?.course_name ?? "Car course";

  // Screenshot nav style; every learner screen stays reachable.
  const rows = [
    { href: "/progress", label: "My Account" },
    { href: "/timetable", label: "Timetable" },
    { href: "/licence", label: "Licence" },
    { href: "/money", label: "Money" },
  ].filter((r) => navItems.some((n) => n.href === r.href));
  const navRow = (r: { href: string; label: string }) => {
    const active = pathname.startsWith(r.href);
    return (
      <Link key={r.href} href={r.href} aria-current={active ? "page" : undefined}
        className={`flex items-center gap-3 rounded-2xl px-3.5 py-3 text-sm transition-colors ${active ? "bg-[#EEF1FF] font-semibold text-[#2E4BFF]" : "font-medium text-[#6B7686] hover:bg-[#F4F7FC] hover:text-[#14181D]"}`}>
        <Icon d={NAV_ICON[r.href]} />
        <span className="flex-1">{r.label}</span>
        <span aria-hidden="true" className="text-[#C3CAD6]">›</span>
      </Link>
    );
  };

  const leftColumn = (
    <>
      <Link href="/timetable" className="flex items-center gap-2.5 text-[19px] font-bold tracking-tight text-[#14181D]">
        <BrandMark className="h-7 w-7 shrink-0" /> FirstGear
      </Link>
      <Link href="/book" className="mt-9 flex items-center justify-between rounded-3xl bg-[#EEF1FF] p-4">
        <span className="text-sm font-semibold leading-snug text-[#14181D]">Book<br />New Lesson</span>
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#2E4BFF] text-xl font-light text-white shadow-[0_8px_18px_rgba(46,75,255,.35)]">+</span>
      </Link>
      <nav aria-label="Primary" className="mt-5 flex flex-col gap-1">{rows.map(navRow)}</nav>
      <div className="mt-auto pt-10">
        <div className="rounded-3xl bg-[#2E4BFF] p-5 text-white">
          <p className="text-sm font-medium leading-snug">Try the new<br />updated<br />Version 13.145</p>
          <Link href="/progress" className="mt-4 block rounded-full bg-white py-2 text-center text-sm font-semibold text-[#14181D]">View</Link>
        </div>
        <div className="mt-6 flex items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#F58FB1] text-[13px] font-semibold text-white">{initials(me.full_name)}</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold text-[#14181D]">{me.full_name}</span>
            <span className="block text-xs leading-snug text-[#9AA3B2]">Learner · {courseName}</span>
          </span>
          <button type="button" onClick={logout} className="shrink-0 text-xs font-medium text-[#9AA3B2] hover:text-[#14181D]">Log out</button>
        </div>
      </div>
    </>
  );

  return (
    <div className="min-h-screen bg-[#E8EDF4] text-[#14181D]">
      <div className="mx-auto max-w-[1320px] p-2 sm:p-4 lg:p-6">
        <div className={`grid overflow-hidden rounded-[32px] bg-white shadow-[0_24px_60px_rgba(30,45,80,.14)] lg:grid-cols-[240px_minmax(0,1fr)] ${isHome ? "xl:grid-cols-[240px_minmax(0,1fr)_320px]" : ""}`}>
          <aside className="hidden flex-col p-7 lg:flex">{leftColumn}</aside>

          <div className="min-w-0">
            <header className="flex items-center justify-between gap-3 px-5 pt-5 lg:hidden">
              <Link href="/timetable" className="flex items-center gap-2.5 text-lg font-bold tracking-tight"><BrandMark className="h-7 w-7" /> FirstGear</Link>
              <button type="button" onClick={() => setMenuOpen((v) => !v)} aria-expanded={menuOpen} aria-controls="learner-mobile-nav"
                className="rounded-full bg-[#EEF1FF] px-4 py-2 text-xs font-semibold text-[#2E4BFF]">{menuOpen ? "Close" : "Menu"}</button>
            </header>
            {menuOpen && (
              <div id="learner-mobile-nav" className="px-5 pt-4 lg:hidden">
                <Link href="/book" className="flex items-center justify-between rounded-3xl bg-[#EEF1FF] p-4">
                  <span className="text-sm font-semibold">Book New Lesson</span>
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#2E4BFF] text-lg text-white">+</span>
                </Link>
                <nav aria-label="Mobile primary" className="mt-3 flex flex-col gap-1">{rows.map(navRow)}</nav>
                <div className="mt-4 flex items-center gap-3 border-t border-[#EEF1F6] pt-4">
                  <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#F58FB1] text-xs font-semibold text-white">{initials(me.full_name)}</span>
                  <span className="flex-1 text-sm font-semibold">{me.full_name}<span className="block text-xs font-normal text-[#9AA3B2]">Learner · {courseName}</span></span>
                  <button type="button" onClick={logout} className="text-xs font-medium text-[#9AA3B2]">Log out</button>
                </div>
              </div>
            )}

            {isHome && (
              <div className="px-5 pt-6 sm:px-8 lg:pt-9">
                <div className="flex items-center justify-between gap-4">
                  <label className="sr-only" htmlFor="learner-search">Search everything</label>
                  <input id="learner-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search everything"
                    className="w-full max-w-md bg-transparent text-sm text-[#14181D] outline-none placeholder:text-[#B7BFCC]" />
                  <Icon d={<><circle cx="11" cy="11" r="7" /><path d="m20 20-3.8-3.8" /></>} className="h-5 w-5 shrink-0 text-[#C3CAD6]" />
                </div>

                <nav aria-label="Learner sections" className="mt-8 flex items-center gap-8 text-[15px]">
                  <Link href="/timetable" aria-current="page" className="border-b-2 border-[#14181D] pb-2 font-semibold text-[#14181D]">Info</Link>
                  <Link href="/progress" className="pb-2 font-medium text-[#B7BFCC] hover:text-[#14181D]">Chat</Link>
                  <Link href="/licence" className="pb-2 font-medium text-[#B7BFCC] hover:text-[#14181D]">Instructor page</Link>
                </nav>

                <div className="mt-6 grid gap-5 sm:grid-cols-3">
                  <Link href="/timetable" className="group">
                    <span className="flex h-52 items-center justify-center rounded-[26px] bg-[#E3F4EC]"><ClipboardArt /></span>
                    <span className="mt-4 block text-[15px] font-semibold">Lesson schedule</span>
                    <span className="mt-0.5 block text-[13px] text-[#9AA3B2]">{upcoming.length} lesson{upcoming.length === 1 ? "" : "s"}</span>
                  </Link>
                  <Link href="/progress" className="group">
                    <span className="flex h-52 items-center justify-center rounded-[26px] bg-[#FDEEF3]"><ChartArt /></span>
                    <span className="mt-4 block text-[15px] font-semibold">Progress analytic</span>
                    <span className="mt-0.5 block text-[13px] text-[#9AA3B2]">{doneThisWeek} done · 1 week</span>
                  </Link>
                  <Link href="/licence" className="group">
                    <span className="flex h-52 items-center justify-center rounded-[26px] bg-[#2E4BFF]"><CardArt /></span>
                    <span className="mt-4 block text-[15px] font-semibold">My test booking</span>
                    <span className="mt-0.5 block text-[13px] text-[#9AA3B2]">{testBookings} booking{testBookings === 1 ? "" : "s"}</span>
                  </Link>
                </div>

                <div className="mt-9 grid gap-8 pb-2 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
                  <section aria-label="Community" className="rounded-[26px] bg-white p-6 text-center shadow-[0_16px_40px_rgba(30,45,80,.10)]">
                    <p className="text-xs font-medium text-[#F58FB1]">Community</p>
                    <h2 className="mt-2 text-[17px] font-semibold leading-snug text-[#2E4BFF]">Join our<br />weekend practice group</h2>
                    <dl className="mt-6 grid grid-cols-2 gap-x-4 gap-y-5 text-left">
                      {[["PLACE", "Kalamassery"], ["TIME", "Sat · 7 am"], ["GOALS", "Hill starts"], ["SEATS", "3 left"]].map(([k, v]) => (
                        <div key={k}>
                          <dt className="text-[10px] font-medium tracking-wider text-[#B7BFCC]">{k}</dt>
                          <dd className="mt-1 flex items-center gap-1.5 text-[13px] font-medium text-[#3A4353]">
                            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#F4F7FC] text-[10px] text-[#9AA3B2]">◎</span>{v}
                          </dd>
                        </div>
                      ))}
                    </dl>
                    <Link href="/book" className="mt-7 block rounded-full bg-[#2E4BFF] py-3 text-sm font-semibold text-white shadow-[0_10px_22px_rgba(46,75,255,.35)]">Join</Link>
                  </section>

                  <section aria-label="Upcoming schedule">
                    <div className="flex items-center justify-between">
                      <h2 className="text-[15px] font-semibold">View all schedule</h2>
                      <Link href="/timetable" aria-label="View all schedule" className="text-[#C3CAD6]">•••</Link>
                    </div>
                    {schedule.length === 0 ? (
                      <p className="mt-5 text-sm leading-relaxed text-[#9AA3B2]">
                        {query ? "No upcoming lessons match that search." : "No upcoming lessons yet — book your next one whenever you're ready."}
                      </p>
                    ) : (
                      <ul className="mt-3">
                        {schedule.map((l, i) => (
                          <li key={l.id}>
                            <Link href="/timetable" className="flex items-center gap-4 py-3.5">
                              <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-[13px] font-semibold text-white ${AVATAR_BG[i % 3]}`}>{initials(l.instructor.name)}</span>
                              <span className="min-w-0 flex-1">
                                <span className="block truncate text-sm font-semibold">{TYPE_TITLE[l.lesson_type] ?? LESSON_TYPE_LABEL[l.lesson_type]}</span>
                                <span className="block truncate text-[13px] text-[#9AA3B2]">{l.instructor.name} · {istDate(l.starts_at)}, {istTime(l.starts_at)}</span>
                              </span>
                              <span aria-hidden="true" className="text-[#C3CAD6]">›</span>
                            </Link>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                </div>

                <div className="mt-6 xl:hidden">
                  <MonthCalendar lessonDays={lessonDays} testDays={testDays} />
                </div>
              </div>
            )}

            <main className="px-5 py-6 sm:px-8">{children}</main>
          </div>

          {isHome && (
            <aside className="hidden border-l border-[#EEF1F6] p-7 xl:block">
              <div className="flex items-center justify-between text-[#9AA3B2]">
                <Icon d={<path d="M5 20v-6M12 20V6M19 20v-9" />} className="h-5 w-5" />
                <Link href="/licence" aria-label="Licence updates" className="relative flex h-10 w-10 items-center justify-center rounded-full bg-[#F8FAFD]">
                  <Icon d={<><path d="M6 16v-5a6 6 0 1 1 12 0v5l1.5 3h-15L6 16Z" /><path d="M10 21a2.2 2.2 0 0 0 4 0" /></>} className="h-5 w-5" />
                  <span className="absolute right-2.5 top-2.5 h-2 w-2 rounded-full bg-[#F58FB1]" />
                </Link>
              </div>
              <div className="mt-9"><MonthCalendar lessonDays={lessonDays} testDays={testDays} /></div>
              <div className="mt-10"><InstructorArt /></div>
            </aside>
          )}
        </div>
      </div>
    </div>
  );
}
