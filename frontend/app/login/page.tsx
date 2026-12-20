"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { BrandMark } from "@/components/Shell";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  { label: "Owner", email: "owner@firstgear.in" },
  { label: "Office", email: "office@firstgear.in" },
  { label: "Instructor · Anita", email: "anita@firstgear.in" },
  { label: "Learner · Aisha", email: "aisha@learner.in" },
  { label: "Learner · Vikram", email: "vikram@learner.in" },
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
      const user = await login(email, password);
      router.replace(user.role === "owner" ? "/dashboard" : user.role === "learner" ? "/home" : "/timetable");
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
    <div className="ln-bg flex min-h-screen flex-col items-center justify-center px-4 py-10 text-ink">
      <div className="w-full max-w-[400px] space-y-6">
        <div className="flex items-center justify-center gap-2.5">
          <BrandMark className="h-8 w-8" />
          <span className="text-xl font-bold tracking-tight text-ink">FirstGear</span>
        </div>

        <div className="rounded-[24px] border border-line bg-card p-6 shadow-float sm:p-7">
          <h1 className="text-xl font-semibold tracking-tight text-ink">Sign in</h1>
          <p className="mt-1 text-xs text-ink-muted">Use your school staff or learner account.</p>

          <form onSubmit={submit} className="mt-5 space-y-4">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Email</span>
              <input
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="office@firstgear.in"
                className="mt-1.5 w-full rounded-[12px] border border-line bg-mist/60 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Password</span>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="mt-1.5 w-full rounded-[12px] border border-line bg-mist/60 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:bg-card focus:outline-none"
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

          <div className="mt-6 border-t border-line pt-4">
            <div className="flex items-center justify-between text-[11px] text-ink-muted">
              <span className="font-medium">Demo accounts</span>
              <span>Hackathon only</span>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => fillDemo(acc.email)}
                  className="rounded-[8px] border border-line bg-mist px-2.5 py-1 text-xs font-medium text-ink transition-colors hover:bg-cream-dark"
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
