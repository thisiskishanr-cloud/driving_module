"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Me } from "@/lib/types";
import { BookIcon, ChevronIcon, HomeIcon, LicenceIcon, ProgressIcon, UserIcon, WalletIcon } from "./icons";

// Same destinations the learner already had; only "Timetable" became "Home" (the dashboard).
const LEARNER_NAV = [
  { href: "/home", label: "Home", Icon: HomeIcon },
  { href: "/book", label: "Book lesson", Icon: BookIcon },
  { href: "/licence", label: "Licence", Icon: LicenceIcon },
  { href: "/progress", label: "Progress", Icon: ProgressIcon },
  { href: "/money", label: "Money", Icon: WalletIcon },
];

export function LearnerNav({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ x: number; w: number } | null>(null);

  // The black "active" pill glides sideways to whichever item is current.
  useLayoutEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    const place = () => {
      const el = nav.querySelector<HTMLElement>('a[aria-current="page"]');
      setPill(el ? { x: el.offsetLeft, w: el.offsetWidth } : null);
    };
    place();
    const ro = new ResizeObserver(place);
    ro.observe(nav);
    return () => ro.disconnect();
  }, [pathname]);

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <header className="ln-glass relative z-40 rounded-[28px] px-3 py-3 sm:px-4">
      <div className="flex items-center gap-2">
        <nav ref={navRef} aria-label="Learner" className="ln-scroll relative -mx-1 flex min-w-0 flex-1 items-center gap-1 overflow-x-auto px-1">
          <span
            aria-hidden="true"
            className="ln-nav-pill absolute left-0 top-1/2 h-[calc(100%-4px)] rounded-[18px]"
            style={{ width: pill?.w ?? 0, transform: `translate3d(${pill?.x ?? 0}px,-50%,0)`, opacity: pill ? 1 : 0 }}
          />
          {LEARNER_NAV.map(({ href, label, Icon }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`group relative z-10 flex shrink-0 items-center gap-2.5 rounded-[18px] px-3.5 py-2.5 text-[15px] font-medium transition-all duration-300 sm:px-5 sm:py-3 ${
                  active ? "text-white" : "text-slate-600 hover:bg-black/[0.04] hover:text-onyx"
                }`}
              >
                <Icon
                  className={`h-[22px] w-[22px] transition-transform duration-300 group-hover:scale-110 ${
                    active ? "text-[#D9383E]" : "text-slate-500"
                  }`}
                />
                <span className="hidden sm:inline">{label}</span>
                <span className="sr-only sm:hidden">{label}</span>
              </Link>
            );
          })}
        </nav>

        <div ref={menuRef} className="relative shrink-0">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-haspopup="menu"
            aria-expanded={open}
            aria-label="Profile menu"
            className="flex items-center gap-1.5 rounded-full p-1 pr-2 transition-colors hover:bg-black/[0.04]"
          >
            <span className="grid h-11 w-11 place-items-center overflow-hidden rounded-full bg-[#CFD5DC] text-white shadow-[0_0_0_2px_#fff,0_0_0_4px_var(--color-racing)] sm:h-12 sm:w-12">
              <UserIcon className="h-7 w-7 translate-y-1 sm:h-8 sm:w-8" />
            </span>
            <ChevronIcon dir="down" className={`h-4 w-4 text-slate-500 transition-transform duration-300 ${open ? "rotate-180" : ""}`} />
          </button>

          {open && (
            <div
              role="menu"
              className="ln-pop absolute right-0 top-[calc(100%+10px)] z-30 w-64 rounded-[20px] bg-white p-2 shadow-[0_24px_50px_-16px_rgb(18_18_20/0.4)] ring-1 ring-black/5"
            >
              <div className="flex items-center gap-3 rounded-[14px] px-3 py-3">
                <span className="grid h-10 w-10 shrink-0 place-items-center overflow-hidden rounded-full bg-[#CFD5DC] text-white">
                  <UserIcon className="h-7 w-7 translate-y-1" />
                </span>
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-slate-900">{me.full_name}</div>
                  <div className="truncate text-xs text-slate-500">{me.email}</div>
                </div>
              </div>
              <div className="my-1 h-px bg-slate-100" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onLogout();
                }}
                className="w-full rounded-[12px] px-3 py-2.5 text-left text-sm font-medium text-slate-700 transition-colors hover:bg-racing-soft hover:text-racing-dark"
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
