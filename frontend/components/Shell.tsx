"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { LearnerNav } from "@/components/learner/LearnerNav";
import { ChevronIcon, UserIcon } from "@/components/learner/icons";

const OWNER_NAV = [
  { href: "/dashboard", label: "Dashboard", show: () => true },
  { href: "/money", label: "Money", show: () => true },
  { href: "/timetable", label: "Timetable", show: () => true },
];

const PARENT_NAV = [
  { href: "/parent", label: "Progress report", show: () => true },
];

const NAV = [
  { href: "/timetable", label: "Timetable", show: () => true },
  { href: "/book", label: "Book lesson", show: (role: string) => role !== "instructor" },
  { href: "/learners", label: "Learners", show: (role: string) => role !== "learner" },
  { href: "/enquiries", label: "Enquiries", show: (role: string) => role === "owner" || role === "office" },
  { href: "/licence", label: "Licence", show: (role: string) => role !== "instructor" },
  { href: "/progress", label: "Progress", show: () => true },
  { href: "/fleet", label: "Fleet", show: (role: string) => role !== "learner" },
  { href: "/money", label: "Money", show: (role: string) => role !== "instructor" },
  { href: "/dashboard", label: "Dashboard", show: (role: string) => role === "owner" },
];

const ROLE_CHIP: Record<Role, string> = {
  owner: "border border-line bg-mist text-ink",
  office: "border border-line bg-mist text-ink-muted",
  instructor: "border border-line bg-mist text-ink-muted",
  learner: "border border-line bg-mist text-ink-muted",
  parent: "border border-line bg-mist text-ink-muted",
};

export function BrandMark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <circle cx="16" cy="16" r="14" fill="#121214" />
      <circle cx="16" cy="16" r="6" fill="#FFFFFF" />
      <path
        d="M16 4.5v3M16 24.5v3M4.5 16h3M24.5 16h3M7.9 7.9l2.1 2.1M22 22l2.1 2.1M24.1 7.9L22 10M10 22l-2.1 2.1"
        stroke="#FFFFFF"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
      <circle cx="16" cy="16" r="2.6" fill="#B81D24" />
    </svg>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const { me, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);
  const isLogin = pathname === "/login";

  useEffect(() => {
    if (!loading && !me && !isLogin) router.replace("/login");
  }, [loading, me, isLogin, router]);

  // Learners land on their dashboard; parents only see their student's progress report.
  useEffect(() => {
    if (me?.role === "learner" && pathname === "/timetable") router.replace("/home");
    if (me?.role === "parent" && pathname !== "/parent") router.replace("/parent");
  }, [me, pathname, router]);

  useEffect(() => {
    setMenuOpen(false);
    setProfileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!profileOpen) return;
    const onDown = (e: MouseEvent) => {
      if (!profileRef.current?.contains(e.target as Node)) setProfileOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setProfileOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [profileOpen]);

  if (isLogin) return <>{children}</>;
  if (loading || !me) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream p-6">
        <div className="flex items-center gap-3 rounded-[20px] border border-line bg-card px-6 py-4">
          <BrandMark className="h-6 w-6 animate-spin" />
          <span className="text-sm font-medium text-ink-muted">Loading FirstGear…</span>
        </div>
      </div>
    );
  }

  // Learners get their own redesigned chrome; staff (owner, office, instructor) keep the bar below.
  if (me.role === "learner") {
    return (
      <div className="ln-bg min-h-screen text-slate-900">
        <div className="mx-auto max-w-[1320px] px-3 pt-3 sm:px-6 sm:pt-5">
          <LearnerNav me={me} onLogout={logout} />
        </div>
        <main key={pathname} className="ln-page mx-auto max-w-[1320px] px-3 py-5 sm:px-6 sm:py-7">
          {children}
        </main>
      </div>
    );
  }

  const navItems =
    me.role === "owner" ? OWNER_NAV : me.role === "parent" ? PARENT_NAV : NAV.filter((n) => n.show(me.role));
  const homeHref = me.role === "owner" ? "/dashboard" : me.role === "parent" ? "/parent" : "/timetable";

  return (
    <div className="ln-bg min-h-screen text-ink">
      <div className="mx-auto max-w-7xl px-3 pt-3 sm:px-6 sm:pt-5">
        <header className="ln-glass relative z-40 rounded-[28px] px-4 py-3 sm:px-6">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-5">
              <Link href={homeHref} className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-ink">
                <BrandMark className="h-7 w-7 shrink-0" />
                <span>FirstGear</span>
              </Link>

              <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
                {navItems.map((n) => {
                  const active = pathname.startsWith(n.href);
                  return (
                    <Link
                      key={n.href}
                      href={n.href}
                      aria-current={active ? "page" : undefined}
                      className={`rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${
                        active ? "bg-onyx text-white shadow-soft" : "text-ink-muted hover:bg-mist hover:text-ink"
                      }`}
                    >
                      {n.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex items-center gap-2 text-sm">
              <div ref={profileRef} className="relative hidden md:block">
                <button
                  type="button"
                  onClick={() => setProfileOpen((v) => !v)}
                  aria-haspopup="menu"
                  aria-expanded={profileOpen}
                  aria-label="Account menu"
                  className="flex items-center gap-1.5 rounded-full p-1 pr-2 transition-colors hover:bg-black/[0.04]"
                >
                  <span className="grid h-9 w-9 place-items-center overflow-hidden rounded-full bg-[#CFD5DC] text-white">
                    <UserIcon className="h-6 w-6 translate-y-1" />
                  </span>
                  <ChevronIcon dir="down" className={`h-4 w-4 text-ink-muted transition-transform duration-200 ${profileOpen ? "rotate-180" : ""}`} />
                </button>
                {profileOpen && (
                  <div
                    role="menu"
                    className="ln-pop absolute right-0 top-[calc(100%+10px)] z-30 w-60 rounded-[20px] border border-line bg-white p-2 shadow-float"
                  >
                    <div className="flex items-center gap-3 rounded-[14px] px-3 py-2.5">
                      <span className="grid h-9 w-9 shrink-0 place-items-center overflow-hidden rounded-full bg-[#CFD5DC] text-white">
                        <UserIcon className="h-6 w-6 translate-y-1" />
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-ink">{me.full_name}</div>
                        <div className="truncate text-xs capitalize text-ink-muted">{me.role}</div>
                      </div>
                    </div>
                    <div className="my-1 h-px bg-line" />
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setProfileOpen(false);
                        logout();
                      }}
                      className="w-full rounded-[12px] px-3 py-2 text-left text-sm font-medium text-ink transition-colors hover:bg-mist"
                    >
                      Log out
                    </button>
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                aria-expanded={menuOpen}
                aria-controls="mobile-nav-menu"
                aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
                className="inline-flex items-center gap-1.5 rounded-[12px] border border-line bg-cream/60 px-3 py-1.5 text-xs font-semibold text-ink md:hidden"
              >
                <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" className="h-4 w-4">
                  {menuOpen ? (
                    <path
                      fillRule="evenodd"
                      d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                      clipRule="evenodd"
                    />
                  ) : (
                    <path
                      fillRule="evenodd"
                      d="M3 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"
                      clipRule="evenodd"
                    />
                  )}
                </svg>
                <span>Menu</span>
              </button>
            </div>
          </div>

          {menuOpen && (
            <nav id="mobile-nav-menu" aria-label="Mobile primary" className="mt-3 border-t border-line pt-3 md:hidden">
              <div className="flex flex-col gap-1">
                {navItems.map((n) => {
                  const active = pathname.startsWith(n.href);
                  return (
                    <Link
                      key={n.href}
                      href={n.href}
                      aria-current={active ? "page" : undefined}
                      className={`rounded-full px-3.5 py-2 text-sm font-medium ${
                        active ? "bg-onyx text-white" : "text-ink-muted hover:bg-mist hover:text-ink"
                      }`}
                    >
                      {n.label}
                    </Link>
                  );
                })}
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-line pt-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-ink">{me.full_name}</span>
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${ROLE_CHIP[me.role]}`}>
                    {me.role}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-[12px] border border-line bg-cream/60 px-3 py-1.5 text-xs font-medium text-ink hover:bg-cream-dark"
                >
                  Log out
                </button>
              </div>
            </nav>
          )}
        </header>
      </div>
      <main className="mx-auto max-w-7xl px-3 py-5 sm:px-6 sm:py-7">{children}</main>
    </div>
  );
}
