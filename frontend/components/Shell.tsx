"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { isStaff, useAuth } from "@/lib/auth";

const NAV = [
  { href: "/timetable", label: "Timetable", show: () => true },
  { href: "/book", label: "Book lesson", show: (role: string) => role !== "instructor" },
  { href: "/learners", label: "Learners", show: (role: string) => role !== "learner" },
  { href: "/enquiries", label: "Enquiries", show: (role: string) => role === "owner" || role === "office" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { me, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const isLogin = pathname === "/login";

  useEffect(() => {
    if (!loading && !me && !isLogin) router.replace("/login");
  }, [loading, me, isLogin, router]);

  if (isLogin) return <>{children}</>;
  if (loading || !me) return <div className="p-8 text-slate-500">Loading…</div>;

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3">
          <Link href="/timetable" className="text-lg font-bold text-brand-700">
            FirstGear
          </Link>
          <nav className="flex gap-1">
            {NAV.filter((n) => n.show(me.role)).map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  pathname.startsWith(n.href) ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-slate-600">
              {me.full_name}{" "}
              <span className={`rounded px-1.5 py-0.5 text-xs ${isStaff(me) ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-700"}`}>
                {me.role}
              </span>
            </span>
            <button onClick={logout} className="rounded-md border border-slate-300 px-2.5 py-1 hover:bg-slate-50">
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </div>
  );
}
