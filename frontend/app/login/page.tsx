"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { BrandMark } from "@/components/Shell";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  { label: "Owner", email: "owner@firstgear.in", isParent: false },
  { label: "Office", email: "office@firstgear.in", isParent: false },
  { label: "Instructor · Anita", email: "anita@firstgear.in", isParent: false },
  { label: "Learner · Aisha", email: "aisha@learner.in", isParent: false },
  { label: "Learner · Vikram", email: "vikram@learner.in", isParent: false },
  { label: "Parent · Aisha", email: "parent.aisha@learner.in", isParent: true },
  { label: "Parent · Vikram", email: "parent.vikram@learner.in", isParent: true },
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [mode, setMode] = useState<"standard" | "parent">("standard");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const normalized = email.trim().toLowerCase();
      const loginEmail = mode === "parent" && !normalized.startsWith("parent.") ? `parent.${normalized}` : normalized;
      const user = await login(loginEmail, password);
      router.replace(
        user.role === "owner"
          ? "/dashboard"
          : user.role === "learner"
            ? "/home"
            : user.role === "parent"
              ? "/parent"
              : "/timetable",
      );
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  function fillDemo(demoEmail: string, isParent: boolean) {
    setMode(isParent ? "parent" : "standard");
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
          <p className="mt-1 text-xs text-ink-muted">
            {mode === "parent"
              ? "Sign in with parent email (parent.<student-email>) and the student's password."
              : "Use your school staff or learner account."}
          </p>

          <div className="mt-4 grid grid-cols-2 gap-1 rounded-[12px] border border-line bg-mist/60 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setMode("standard")}
              className={`rounded-[9px] py-1.5 transition-colors ${
                mode === "standard" ? "bg-card text-ink shadow-soft" : "text-ink-muted hover:text-ink"
              }`}
            >
              Staff / Learner
            </button>
            <button
              type="button"
              onClick={() => setMode("parent")}
              className={`rounded-[9px] py-1.5 transition-colors ${
                mode === "parent" ? "bg-card text-ink shadow-soft" : "text-ink-muted hover:text-ink"
              }`}
            >
              Parent
            </button>
          </div>

          <form onSubmit={submit} className="mt-4 space-y-4">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">
                {mode === "parent" ? "Parent email" : "Email"}
              </span>
              <input
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={mode === "parent" ? "parent.aisha@learner.in" : "office@firstgear.in"}
                className="mt-1.5 w-full rounded-[12px] border border-line bg-mist/60 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:bg-card focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">
                {mode === "parent" ? "Student password" : "Password"}
              </span>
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
                  onClick={() => fillDemo(acc.email, acc.isParent)}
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
