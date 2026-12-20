"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { BrandMark } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import { LOGIN_HERO } from "./hero";

const DEMO_ACCOUNTS = [
  { label: "Owner", email: "owner@firstgear.in", chip: "bg-butter text-ink" },
  { label: "Office", email: "office@firstgear.in", chip: "bg-sky text-ink" },
  { label: "Instructor · Anita", email: "anita@firstgear.in", chip: "bg-lavender text-ink" },
  { label: "Learner · Aisha", email: "aisha@learner.in", chip: "bg-mint text-ink" },
  { label: "Learner · Vikram", email: "vikram@learner.in", chip: "bg-peach text-ink" },
];

/* The day as the timetable sees it: 06:00–20:00, 45-minute lessons, pickup buffers between. */
const DAY_BLOCKS = [
  { time: "06:00", label: "Scooter · Activa", tone: "bg-mint/90 text-ink" },
  { time: "07:00", label: "Car · Dzire", tone: "bg-sky/90 text-ink" },
  { time: "09:30", label: "Theory", tone: "bg-lavender/90 text-ink" },
  { time: "16:00", label: "Car · Tiago AMT", tone: "bg-peach/90 text-ink" },
];

const FEATURES = [
  "Travel-buffered timetable",
  "30-day LL to DL pipeline",
  "20-lesson course tracking",
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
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

  const inputClass =
    "mt-1.5 w-full rounded-[14px] border border-line bg-mist/80 px-4 py-3.5 text-sm text-ink shadow-[inset_0_1px_2px_rgb(18_18_20/0.04)] transition duration-300 placeholder:text-ink-muted/50 hover:border-ink/25 focus:border-ink focus:bg-card focus:outline-none focus:ring-4 focus:ring-racing/15";

  return (
    <div className="ln-bg min-h-screen text-ink">
      <div className="mx-auto flex min-h-screen max-w-6xl items-center px-4 py-6 sm:px-6 lg:px-8">
        <div className="lg-shell grid w-full overflow-hidden rounded-[32px] lg:grid-cols-[1.18fr_1fr]">
          {/* Left: cinematic hero — dual-control hatchback at dawn, glass timetable floating over it */}
          <section className="relative isolate flex min-h-[420px] flex-col overflow-hidden bg-onyx text-white sm:min-h-[520px] lg:min-h-[720px]">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={LOGIN_HERO}
              alt="White dual-control driving school hatchback on a wet Pune street at dawn, red light reflecting on the road"
              className="lg-hero-img absolute inset-0 -z-30 h-full w-full object-cover object-[50%_72%]"
            />
            {/* grade: deepen top for type, vignette edges, red bloom low-left */}
            <div
              aria-hidden="true"
              className="absolute inset-0 -z-20 bg-[linear-gradient(180deg,rgb(9_9_12/0.88)_0%,rgb(9_9_12/0.45)_34%,rgb(9_9_12/0.05)_55%,rgb(9_9_12/0.55)_100%)]"
            />
            <div
              aria-hidden="true"
              className="absolute inset-0 -z-10 bg-[radial-gradient(90%_60%_at_8%_92%,rgb(232_38_47/0.28),transparent_55%),radial-gradient(120%_90%_at_50%_40%,transparent_55%,rgb(0_0_0/0.45)_100%)]"
            />
            <div aria-hidden="true" className="lg-grain absolute inset-0 -z-10" />

            <div className="flex items-center gap-3 p-6 sm:p-10 sm:pb-0">
              <BrandMark className="h-11 w-11 rounded-full shadow-[0_8px_24px_-8px_rgb(0_0_0/0.8)] ring-1 ring-white/30" />
              <span className="text-2xl font-bold tracking-[-0.02em]">FirstGear</span>
              <span className="ml-auto hidden items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-1.5 text-xs font-medium text-white/85 backdrop-blur-md sm:flex">
                <span className="h-1.5 w-1.5 rounded-full bg-racing shadow-[0_0_10px_2px_rgb(232_38_47/0.8)]" />
                Pune · 06:00–20:00
              </span>
            </div>

            <div className="px-6 pt-8 sm:px-10 sm:pt-10">
              <h1 className="max-w-md text-[34px] font-semibold leading-[1.08] tracking-[-0.025em] [text-shadow:0_2px_30px_rgb(0_0_0/0.55)] sm:text-[44px]">
                Driving school timetable, fleet &amp; RTO records.
              </h1>
              <p className="mt-3.5 max-w-md text-sm leading-relaxed text-white/75 [text-shadow:0_1px_16px_rgb(0_0_0/0.6)]">
                Book 45-minute dual-control lessons with travel buffers, track 30-day LL
                windows, and log ₹ payments per learner.
              </p>
            </div>

            <div className="mt-auto space-y-3 p-6 sm:p-10">
              {/* glass timetable strip */}
              <div className="rounded-[20px] border border-white/25 bg-white/10 p-2.5 shadow-[0_24px_50px_-20px_rgb(0_0_0/0.75)] backdrop-blur-xl">
                <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4" aria-hidden="true">
                  {DAY_BLOCKS.map((block) => (
                    <div
                      key={block.time}
                      className={`${block.tone} rounded-[13px] px-3 py-2.5 shadow-[inset_0_1px_0_rgb(255_255_255/0.65),0_6px_16px_-8px_rgb(0_0_0/0.5)] transition duration-300 hover:-translate-y-0.5`}
                    >
                      <div className="text-xs font-bold leading-none tracking-tight">{block.time}</div>
                      <div className="mt-1.5 truncate text-[11px] font-medium leading-none opacity-75">
                        {block.label}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {FEATURES.map((feature) => (
                  <span
                    key={feature}
                    className="rounded-full border border-white/25 bg-black/30 px-3.5 py-1.5 text-xs font-semibold text-white/90 backdrop-blur-md transition duration-300 hover:border-white/45 hover:bg-black/45"
                  >
                    {feature}
                  </span>
                ))}
              </div>
            </div>
          </section>

          {/* Right: sign-in, unchanged wiring */}
          <section className="relative flex items-center bg-card p-6 sm:p-10">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 bg-[radial-gradient(70%_45%_at_100%_0%,rgb(232_38_47/0.05),transparent_60%)]"
            />
            <div className="relative mx-auto w-full max-w-md">
              <h2 className="text-[26px] font-semibold tracking-[-0.02em] text-ink">
                Sign in to FirstGear
              </h2>
              <p className="mt-1.5 text-sm text-ink-muted">
                Owner, office, instructors and learners use the same door.
              </p>

              <form onSubmit={submit} className="mt-8 space-y-4">
                <div>
                  <label htmlFor="login-email" className="text-xs font-medium text-ink-muted">
                    Email
                  </label>
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="username"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="office@firstgear.in"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="login-password" className="text-xs font-medium text-ink-muted">
                    Password
                  </label>
                  <div className="relative">
                    <input
                      id="login-password"
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className={`${inputClass} pr-16`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-pressed={showPassword}
                      className="absolute right-2 top-1/2 mt-[3px] -translate-y-1/2 rounded-[8px] px-2 py-1 text-xs font-semibold text-ink-muted transition hover:bg-mist hover:text-ink"
                    >
                      {showPassword ? "Hide" : "Show"}
                    </button>
                  </div>
                </div>

                <ErrorBox error={error} />

                <button
                  disabled={busy}
                  className="ln-red lg-sheen w-full rounded-[14px] py-3.5 text-sm font-semibold tracking-[0.01em] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {busy ? "Signing in…" : "Sign in"}
                </button>
              </form>

              <div className="mt-8 border-t border-line pt-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-muted">Demo accounts</span>
                  <span className="text-[11px] text-ink-muted">Hackathon only</span>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {DEMO_ACCOUNTS.map((acc) => (
                    <button
                      key={acc.email}
                      type="button"
                      aria-pressed={email === acc.email}
                      onClick={() => fillDemo(acc.email)}
                      className={`rounded-[10px] px-3 py-1.5 text-xs font-medium shadow-[inset_0_1px_0_rgb(255_255_255/0.6)] transition duration-300 hover:-translate-y-px hover:shadow-[0_8px_18px_-8px_rgb(18_18_20/0.45)] ${
                        email === acc.email ? "ring-2 ring-ink ring-offset-1" : ""
                      } ${acc.chip}`}
                    >
                      {acc.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
