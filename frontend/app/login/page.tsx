"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { BrandMark } from "@/components/Shell";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  { label: "Owner", email: "owner@firstgear.in", chip: "bg-butter text-ink" },
  { label: "Office", email: "office@firstgear.in", chip: "bg-sky text-ink" },
  { label: "Instructor · Anita", email: "anita@firstgear.in", chip: "bg-lavender text-ink" },
  { label: "Learner · Aisha", email: "aisha@learner.in", chip: "bg-mint text-ink" },
  { label: "Learner · Vikram", email: "vikram@learner.in", chip: "bg-peach text-ink" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      router.replace("/timetable");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  function fillDemo(demoEmail: string) {
    setEmail(demoEmail);
    setPassword("FirstGear@123");
    setError(null);
  }

  return (
    <div className="min-h-screen bg-cream text-ink">
      <div className="mx-auto grid min-h-screen max-w-6xl items-center gap-8 px-4 py-8 lg:grid-cols-2 lg:gap-12 lg:px-8">
        <div className="space-y-6 rounded-[20px] bg-gradient-to-br from-cream via-cream to-butter/40 p-6 sm:p-8">
          <div className="flex items-center gap-3">
            <BrandMark className="h-10 w-10" />
            <span className="text-2xl font-bold tracking-tight text-ink">FirstGear</span>
          </div>
          <div className="space-y-3">
            <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-[32px] sm:leading-tight">
              Calm, conflict-free scheduling for your driving school.
            </h1>
            <p className="max-w-md text-sm leading-relaxed text-ink-muted">
              Manage instructors, dual-control vehicles, pickup buffers, and enquiries in one warm, clear workspace.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <span className="rounded-full bg-mint px-3.5 py-1.5 text-xs font-semibold text-ink">
              Live timetable &amp; travel buffers
            </span>
            <span className="rounded-full bg-sky px-3.5 py-1.5 text-xs font-semibold text-ink">
              Enquiry-to-learner pipeline
            </span>
            <span className="rounded-full bg-lavender px-3.5 py-1.5 text-xs font-semibold text-ink">
              20-lesson package tracking
            </span>
          </div>
        </div>

        <div className="mx-auto w-full max-w-md rounded-[20px] bg-card p-6 shadow-float sm:p-8">
          <div className="mb-6">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Account access
            </div>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Sign in to FirstGear</h2>
          </div>

          <form onSubmit={submit} className="space-y-4">
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Email</span>
              <input
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="office@firstgear.in"
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Password</span>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="mt-1.5 w-full rounded-[12px] border border-line bg-cream/40 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>

            <ErrorBox error={error} />

            <button
              disabled={busy}
              className="w-full rounded-[12px] bg-primary py-2.5 text-sm font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
            >
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <div className="mt-6 border-t border-line pt-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Demo logins
              </span>
              <span className="text-[11px] text-ink-muted">Hackathon-only · remove later</span>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => fillDemo(acc.email)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-transform hover:scale-[1.02] ${acc.chip}`}
                >
                  {acc.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
