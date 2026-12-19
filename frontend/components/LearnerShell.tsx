"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { istDate, istTime, istToday, shiftDate, TZ } from "@/lib/time";
import type { Lesson, LicenceCase, Me } from "@/lib/types";
import { BrandMark } from "./BrandMark";

interface NavItem {
  href: string;
  label: string;
}

const CARDS = [
  {
    href: "/timetable",
    title: "Lesson schedule",
    text: "Your day at a glance, lesson by lesson.",
    pastel: "bg-[#DCEBF9] text-[#1C2420]",
  },
  {
    href: "/book",
    title: "Book a lesson",
    text: "Pick a slot with your instructor and car.",
    pastel: "bg-[#D9EFE3] text-[#1C2420]",
  },
  {
    href: "/progress",
    title: "Progress analytic",
    text: "Readiness, skill ratings and practice tests.",
    pastel: "bg-[#E4DEF7] text-[#1C2420]",
  },
  {
    href: "/licence",
    title: "My test booking",
    text: "Learner licence, test window and attempts.",
    pastel: "bg-[#FBEBC8] text-[#1C2420]",
  },
  {
    href: "/money",
    title: "Payments",
    text: "Your bill, payments and balance.",
    pastel: "bg-[#FBE3D3] text-[#1C2420]",
  },
];

const NAV_ICONS: Record<string, React.ReactNode> = {
  "/timetable": (
    <>
      <rect x="3" y="5" width="18" height="16" rx="3" />
      <path d="M3 10h18M8 3v4M16 3v4" />
    </>
  ),
  "/book": (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v8M8 12h8" />
    </>
  ),
  "/licence": (
    <>
      <rect x="3" y="5" width="18" height="14" rx="3" />
      <circle cx="9" cy="11" r="2" />
      <path d="M5.5 17c.7-1.6 2-2.4 3.5-2.4S11.8 15.4 12.5 17M15 9h4M15 13h4" />
    </>
  ),
  "/progress": <path d="M4 20V10M10 20V4M16 20v-8M22 20H2" />,
  "/money": (
    <>
      <rect x="3" y="6" width="18" height="13" rx="3" />
      <path d="M3 10h18M7 15h4" />
    </>
  ),
};

function NavIcon({ href }: { href: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="h-5 w-5 shrink-0"
    >
      {NAV_ICONS[href] ?? <circle cx="12" cy="12" r="8" />}
    </svg>
  );
}

const istYmd = (iso: string) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(iso),
  );

function MonthCalendar({ lessonDays, testDays }: { lessonDays: Set<string>; testDays: Set<string> }) {
  const today = istToday();
  const [offset, setOffset] = useState(0);
  const base = new Date(`${today.slice(0, 7)}-01T12:00:00+05:30`);
  base.setUTCMonth(base.getUTCMonth() + offset);
  const year = base.getUTCFullYear();
  const month = base.getUTCMonth();
  const first = new Date(Date.UTC(year, month, 1));
  const startPad = (first.getUTCDay() + 6) % 7; // Monday first
  const daysInMonth = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const label = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" }).format(first);
  const cells: (string | null)[] = [
    ...Array.from({ length: startPad }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) =>
      `${year}-${String(month + 1).padStart(2, "0")}-${String(i + 1).padStart(2, "0")}`,
    ),
  ];

  return (
    <section aria-label="Calendar" className="rounded-[22px] bg-[#F4F7FC] p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-ink">{label}</h2>
        <div className="flex gap-1">
          <button
            type="button"
            aria-label="Previous month"
            onClick={() => setOffset((v) => v - 1)}
            className="rounded-full bg-white px-2.5 py-1 text-sm text-ink shadow-soft"
          >
            ‹
          </button>
          <button
            type="button"
            aria-label="Next month"
            onClick={() => setOffset((v) => v + 1)}
            className="rounded-full bg-white px-2.5 py-1 text-sm text-ink shadow-soft"
          >
            ›
          </button>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-7 gap-1 text-center text-[11px] font-medium text-ink-muted">
        {["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map((d) => (
          <span key={d}>{d}</span>
        ))}
      </div>
      <div className="mt-1 grid grid-cols-7 gap-1 text-center text-[13px]">
        {cells.map((ymd, i) =>
          ymd === null ? (
            <span key={`pad-${i}`} />
          ) : (
            <span
              key={ymd}
              className={`relative rounded-full py-1.5 ${
                ymd === today ? "bg-[#2451E6] font-semibold text-white" : "text-ink"
              }`}
            >
              {Number(ymd.slice(8))}
              {(lessonDays.has(ymd) || testDays.has(ymd)) && (
                <span className="absolute inset-x-0 -bottom-0.5 flex justify-center gap-0.5">
                  {lessonDays.has(ymd) && (
                    <span className={`h-1 w-1 rounded-full ${ymd === today ? "bg-white" : "bg-[#2451E6]"}`} />
                  )}
                  {testDays.has(ymd) && <span className="h-1 w-1 rounded-full bg-[#F2A81D]" />}
                </span>
              )}
            </span>
          ),
        )}
      </div>
      <p className="mt-3 flex gap-4 text-[11px] text-ink-muted">
        <span className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-[#2451E6]" /> Lesson
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-[#F2A81D]" /> Licence test
        </span>
      </p>
    </section>
  );
}

export function LearnerShell({
  me,
  navItems,
  pathname,
  logout,
  children,
}: {
  me: Me;
  navItems: NavItem[];
  pathname: string;
  logout: () => void;
  children: React.ReactNode;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [cases, setCases] = useState<LicenceCase[]>([]);
  const [activeCard, setActiveCard] = useState(0);
  const [paused, setPaused] = useState(false);
  const cardRefs = useRef<(HTMLAnchorElement | null)[]>([]);
  const isHome = pathname.startsWith("/timetable");

  useEffect(() => setMenuOpen(false), [pathname]);

  useEffect(() => {
    if (!isHome) return;
    let cancelled = false;
    const from = shiftDate(istToday(), -31);
    const to = shiftDate(istToday(), 62);
    Promise.allSettled([
      api<Lesson[]>("/lessons", { query: { from, to } }),
      api<LicenceCase[]>("/licence/me"),
    ]).then(([les, lic]) => {
      if (cancelled) return;
      if (les.status === "fulfilled") setLessons(les.value);
      if (lic.status === "fulfilled") setCases(lic.value);
    });
    return () => {
      cancelled = true;
    };
  }, [isHome]);

  useEffect(() => {
    if (!isHome || paused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = window.setInterval(() => setActiveCard((v) => (v + 1) % CARDS.length), 3500);
    return () => window.clearInterval(t);
  }, [isHome, paused]);

  useEffect(() => {
    cardRefs.current[activeCard]?.scrollIntoView({ behavior: "smooth", inline: "nearest", block: "nearest" });
  }, [activeCard]);

  const lessonDays = useMemo(
    () => new Set(lessons.filter((l) => l.status !== "cancelled").map((l) => istYmd(l.starts_at))),
    [lessons],
  );
  const testDays = useMemo(
    () =>
      new Set(
        cases.flatMap((c) => c.attempts.map((a) => a.test_date?.slice(0, 10)).filter(Boolean) as string[]),
      ),
    [cases],
  );
  const upcoming = useMemo(
    () =>
      lessons
        .filter((l) => l.status === "scheduled" && new Date(l.ends_at).getTime() >= Date.now())
        .sort((a, b) => a.starts_at.localeCompare(b.starts_at)),
    [lessons],
  );
  const schedule = useMemo(() => {
    const q = query.trim().toLowerCase();
    const rows = q
      ? upcoming.filter((l) =>
          [l.course.name, l.instructor.name, l.vehicle?.registration_number ?? "", l.lesson_type, istDate(l.starts_at)]
            .join(" ")
            .toLowerCase()
            .includes(q),
        )
      : upcoming;
    return rows.slice(0, 6);
  }, [upcoming, query]);
  const next = upcoming[0];

  const navLink = (n: NavItem) => {
    const active = pathname.startsWith(n.href);
    return (
      <Link
        key={n.href}
        href={n.href}
        aria-current={active ? "page" : undefined}
        className={`flex items-center gap-3 rounded-full px-4 py-2.5 text-sm font-medium transition-colors ${
          active ? "bg-[#2451E6] text-white" : "text-ink-muted hover:bg-[#EEF3FB] hover:text-ink"
        }`}
      >
        <NavIcon href={n.href} />
        {n.label}
      </Link>
    );
  };

  return (
    <div className="min-h-screen bg-[#DCE6F2] text-ink">
      <div className="mx-auto max-w-[1440px] p-2 sm:p-4 lg:p-6">
        <div
          className={`grid overflow-hidden rounded-[28px] bg-white shadow-float lg:grid-cols-[228px_minmax(0,1fr)] ${
            isHome ? "xl:grid-cols-[228px_minmax(0,1fr)_308px]" : ""
          }`}
        >
          {/* Left nav */}
          <aside className="hidden flex-col gap-1 border-r border-[#E7EDF5] p-5 lg:flex">
            <Link href="/timetable" className="mb-5 flex items-center gap-2.5 text-lg font-bold tracking-tight">
              <BrandMark className="h-7 w-7 shrink-0" />
              FirstGear
            </Link>
            <Link
              href="/book"
              className="mb-4 rounded-full bg-[#2451E6] px-4 py-3 text-center text-sm font-semibold text-white transition-colors hover:bg-[#1B3FB8]"
            >
              Book new lesson
            </Link>
            <nav aria-label="Primary" className="flex flex-col gap-1">
              {navItems.map(navLink)}
            </nav>
            <div className="mt-auto space-y-4 pt-6">
              <div className="rounded-[20px] bg-[#2451E6] p-4 text-white">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-white/70">Next up</p>
                <p className="mt-1.5 text-sm font-medium leading-snug">
                  {next
                    ? `${next.course.name} · ${istDate(next.starts_at)}, ${istTime(next.starts_at)}`
                    : "No lesson booked yet. Pick a slot that suits you."}
                </p>
                <Link href={next ? "/timetable" : "/book"} className="mt-3 inline-block rounded-full bg-white px-3.5 py-1.5 text-xs font-semibold text-[#2451E6]">
                  {next ? "View schedule" : "Book a lesson"}
                </Link>
              </div>
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{me.full_name}</p>
                  <span className="mt-0.5 inline-block rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide">
                    {me.role}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  className="shrink-0 rounded-[12px] border border-line px-3 py-1.5 text-xs font-medium hover:bg-[#EEF3FB]"
                >
                  Log out
                </button>
              </div>
            </div>
          </aside>

          {/* Centre */}
          <div className="min-w-0">
            <header className="flex items-center justify-between gap-3 border-b border-[#E7EDF5] px-4 py-3 sm:px-6 lg:hidden">
              <Link href="/timetable" className="flex items-center gap-2.5 text-lg font-bold tracking-tight">
                <BrandMark className="h-7 w-7 shrink-0" />
                FirstGear
              </Link>
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                aria-expanded={menuOpen}
                aria-controls="learner-mobile-nav"
                aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
                className="rounded-[12px] border border-line px-3 py-1.5 text-xs font-semibold"
              >
                {menuOpen ? "Close" : "Menu"}
              </button>
            </header>
            {menuOpen && (
              <nav id="learner-mobile-nav" aria-label="Mobile primary" className="border-b border-[#E7EDF5] px-4 py-3 lg:hidden">
                <div className="flex flex-col gap-1">{navItems.map(navLink)}</div>
                <div className="mt-3 flex items-center justify-between border-t border-[#E7EDF5] pt-3">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium">{me.full_name}</span>
                    <span className="rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide">
                      {me.role}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={logout}
                    className="rounded-[12px] border border-line px-3 py-1.5 text-xs font-medium"
                  >
                    Log out
                  </button>
                </div>
              </nav>
            )}

            {isHome && (
              <div className="px-4 pt-5 sm:px-6">
                <label className="sr-only" htmlFor="learner-schedule-search">
                  Search your schedule
                </label>
                <input
                  id="learner-schedule-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search lessons, instructor, car…"
                  className="w-full rounded-full border border-[#E7EDF5] bg-[#F4F7FC] px-5 py-3 text-sm outline-none placeholder:text-ink-muted focus:border-[#2451E6]"
                />

                <div
                  className="mt-4 flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2"
                  onMouseEnter={() => setPaused(true)}
                  onMouseLeave={() => setPaused(false)}
                  onFocus={() => setPaused(true)}
                  onBlur={() => setPaused(false)}
                >
                  {CARDS.map((c, i) => (
                    <Link
                      key={c.href}
                      ref={(el) => {
                        cardRefs.current[i] = el;
                      }}
                      href={c.href}
                      onMouseEnter={() => setActiveCard(i)}
                      className={`w-[210px] shrink-0 snap-start rounded-[22px] p-4 transition-colors ${
                        i === activeCard ? "bg-[#2451E6] text-white" : c.pastel
                      }`}
                    >
                      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white/70 text-[#2451E6]">
                        <NavIcon href={c.href} />
                      </span>
                      <span className="mt-3 block text-[15px] font-semibold leading-snug">{c.title}</span>
                      <span className={`mt-1 block text-[13px] leading-snug ${i === activeCard ? "text-white/85" : "text-ink-muted"}`}>
                        {c.text}
                      </span>
                    </Link>
                  ))}
                </div>

                <section aria-label="Upcoming schedule" className="mt-2">
                  <h2 className="text-sm font-semibold">Your schedule</h2>
                  {schedule.length === 0 ? (
                    <p className="mt-2 rounded-[18px] bg-[#F4F7FC] px-4 py-3 text-sm text-ink-muted">
                      {query
                        ? "No upcoming lessons match that search."
                        : "No upcoming lessons. Book your next one whenever you're ready."}
                    </p>
                  ) : (
                    <ul className="mt-2 divide-y divide-[#E7EDF5]">
                      {schedule.map((l) => (
                        <li key={l.id} className="flex items-center gap-3 py-3">
                          <span className="flex h-10 w-10 shrink-0 flex-col items-center justify-center rounded-[14px] bg-[#EEF3FB] text-[#2451E6]">
                            <span className="text-[13px] font-bold leading-none">{istYmd(l.starts_at).slice(8)}</span>
                            <span className="text-[9px] font-semibold uppercase">
                              {new Intl.DateTimeFormat("en-IN", { timeZone: TZ, month: "short" }).format(new Date(l.starts_at))}
                            </span>
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-sm font-medium">
                              {l.course.name} with {l.instructor.name}
                            </span>
                            <span className="block text-[13px] text-ink-muted">
                              {istTime(l.starts_at)}–{istTime(l.ends_at)}
                              {l.vehicle ? ` · ${l.vehicle.registration_number}` : ""}
                              {l.pickup ? " · pickup" : ""}
                            </span>
                          </span>
                          <span className="shrink-0 rounded-full bg-sky px-2.5 py-0.5 text-[11px] font-semibold capitalize">
                            {l.status.replace("_", " ")}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <div className="mt-4 xl:hidden">
                  <MonthCalendar lessonDays={lessonDays} testDays={testDays} />
                </div>
              </div>
            )}

            <main className="px-4 py-5 sm:px-6 sm:py-6">{children}</main>
          </div>

          {/* Right rail */}
          {isHome && (
            <aside className="hidden border-l border-[#E7EDF5] p-5 xl:block">
              <MonthCalendar lessonDays={lessonDays} testDays={testDays} />
              <section aria-label="Licence test" className="mt-4 rounded-[22px] bg-[#F4F7FC] p-4">
                <h2 className="text-sm font-semibold">Licence</h2>
                {cases.length === 0 ? (
                  <p className="mt-1.5 text-[13px] leading-snug text-ink-muted">
                    Your licence pipeline will appear here once it starts.
                  </p>
                ) : (
                  cases.map((c) => (
                    <p key={c.id} className="mt-1.5 text-[13px] leading-snug text-ink-muted">
                      {c.course_name}: {c.column.replaceAll("_", " ")}
                      {c.earliest_test_date ? ` · earliest test ${c.earliest_test_date}` : ""}
                      {c.ll_expiry_date ? ` · LL expires ${c.ll_expiry_date}` : ""}
                    </p>
                  ))
                )}
                <Link href="/licence" className="mt-3 inline-block rounded-full bg-[#2451E6] px-3.5 py-1.5 text-xs font-semibold text-white">
                  Open licence
                </Link>
              </section>
            </aside>
          )}
        </div>
      </div>
    </div>
  );
}
