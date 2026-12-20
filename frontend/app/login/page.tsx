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

/* The day as the timetable sees it: 06:00–20:00, 45-minute lessons, pickup buffers between. */
const DAY_BLOCKS = [
  { time: "06:00", label: "Scooter · Activa", tone: "bg-mint text-ink", width: "w-[18%]" },
  { time: "07:00", label: "Car · Dzire", tone: "bg-sky text-ink", width: "w-[26%]" },
  { time: "09:30", label: "Theory", tone: "bg-lavender text-ink", width: "w-[16%]" },
  { time: "16:00", label: "Car · Tiago AMT", tone: "bg-peach text-ink", width: "w-[24%]" },
];

function RouteArt() {
  return (
    <svg viewBox="0 0 520 240" fill="none" aria-hidden="true" className="h-auto w-full">
      {/* street grid */}
      <g stroke="rgb(255 255 255 / 0.07)" strokeWidth="1">
        {Array.from({ length: 12 }, (_, i) => (
          <line key={`v${i}`} x1={20 + i * 44} y1="0" x2={20 + i * 44} y2="240" />
        ))}
        {Array.from({ length: 6 }, (_, i) => (
          <line key={`h${i}`} x1="0" y1={20 + i * 44} x2="520" y2={20 + i * 44} />
        ))}
      </g>
      {/* the lesson route: home pickup to the school, then out on the road */}
      <path
        d="M36 196 C120 196 128 120 204 116 C280 112 292 168 368 150 C424 137 452 84 486 52"
        stroke="rgb(255 255 255 / 0.22)"
        strokeWidth="10"
        strokeLinecap="round"
      />
      <path
        d="M36 196 C120 196 128 120 204 116 C280 112 292 168 368 150 C424 137 452 84 486 52"
        stroke="#E8262F"
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray="1 9"
      />
      {/* pickup point */}
      <circle cx="36" cy="196" r="7" fill="#121214" stroke="#fff" strokeWidth="3" />
      {/* school */}
      <circle cx="204" cy="116" r="16" fill="#fff" />
      <circle cx="204" cy="116" r="6.5" fill="#121214" />
      <circle cx="204" cy="116" r="2.8" fill="#E8262F" />
      {/* RTO test */}
      <circle cx="486" cy="52" r="10" fill="#E8262F" stroke="#fff" strokeWidth="3" />
      <path d="M481.5 52.5l3.2 3.2 5.8-6.4" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      {/* dual-control car on the route */}
      <g transform="translate(318 128)">
        <path
          d="M4 26c2-9 8-13 18-15l10-9c2-2 5-3 8-3h34c4 0 7 1 10 4l9 8c12 2 19 6 21 15l1 8H4v-8Z"
          fill="#fff"
        />
        <path d="M38 11l7-7h26l8 7H38Z" fill="#121214" opacity="0.88" />
        <circle cx="28" cy="35" r="8" fill="#121214" stroke="#fff" strokeWidth="3" />
        <circle cx="92" cy="35" r="8" fill="#121214" stroke="#fff" strokeWidth="3" />
        <rect x="104" y="20" width="10" height="5" rx="2.5" fill="#E8262F" />
      </g>
    </svg>
  );
}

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
    "mt-1.5 w-full rounded-[12px] border border-line bg-mist px-3.5 py-3 text-sm text-ink placeholder:text-ink-muted/60 transition focus:border-ink focus:bg-card focus:outline-none focus:ring-4 focus:ring-racing/15";

  return (
    <div className="ln-bg min-h-screen text-ink">
      <div className="mx-auto flex min-h-screen max-w-6xl items-center px-4 py-6 sm:px-6 lg:px-8">
        <div className="ln-card grid w-full overflow-hidden rounded-[28px] lg:grid-cols-[1.15fr_1fr]">
          {/* Left: the school day, in the onyx/racing studio scheme */}
          <section className="ln-dark relative overflow-hidden p-6 sm:p-10">
            <div className="relative flex items-center gap-3">
              <BrandMark className="h-10 w-10 rounded-full ring-1 ring-white/25" />
              <span className="text-2xl font-bold tracking-tight">FirstGear</span>
              <span className="ml-auto hidden text-xs font-medium text-white/60 sm:block">
                Pune · 06:00–20:00
              </span>
            </div>

            <h1 className="relative mt-8 max-w-md text-3xl font-semibold leading-tight tracking-tight sm:mt-12 sm:text-[40px] sm:leading-[1.12]">
              Driving school timetable, fleet &amp; RTO records.
            </h1>
            <p className="relative mt-3 max-w-md text-sm leading-relaxed text-white/70">
              Book 45-minute dual-control lessons with travel buffers, track 30-day LL
              windows, and log ₹ payments per learner.
            </p>

            <div className="relative mt-6 hidden sm:block">
              <RouteArt />
              <div className="flex justify-between text-[11px] font-medium text-white/55">
                <span>Home pickup</span>
                <span>FirstGear</span>
                <span>RTO test</span>
              </div>
            </div>

            <div className="relative mt-6 space-y-2">
              <div className="flex gap-1.5" aria-hidden="true">
                {DAY_BLOCKS.map((block) => (
                  <div
                    key={block.time}
                    className={`${block.width} ${block.tone} rounded-[10px] px-2.5 py-2`}
                  >
                    <div className="text-[11px] font-bold leading-none">{block.time}</div>
                    <div className="mt-1 truncate text-[11px] font-medium leading-none opacity-80">
                      {block.label}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2 pt-2">
                <span className="rounded-full bg-mint px-3.5 py-1.5 text-xs font-semibold text-ink">
                  Travel-buffered timetable
                </span>
                <span className="rounded-full bg-sky px-3.5 py-1.5 text-xs font-semibold text-ink">
                  30-day LL to DL pipeline
                </span>
                <span className="rounded-full bg-lavender px-3.5 py-1.5 text-xs font-semibold text-ink">
                  20-lesson course tracking
                </span>
              </div>
            </div>
          </section>

          {/* Right: sign-in, unchanged wiring */}
          <section className="flex items-center bg-card p-6 sm:p-10">
            <div className="mx-auto w-full max-w-md">
              <h2 className="text-2xl font-semibold tracking-tight text-ink">
                Sign in to FirstGear
              </h2>
              <p className="mt-1.5 text-sm text-ink-muted">
                Owner, office, instructors and learners use the same door.
              </p>

              <form onSubmit={submit} className="mt-7 space-y-4">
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
                  className="ln-red w-full rounded-[12px] py-3 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {busy ? "Signing in…" : "Sign in"}
                </button>
              </form>

              <div className="mt-7 border-t border-line pt-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-muted">Demo accounts</span>
                  <span className="text-[11px] text-ink-muted">Hackathon only</span>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {DEMO_ACCOUNTS.map((acc) => (
                    <button
                      key={acc.email}
                      type="button"
                      aria-pressed={email === acc.email}
                      onClick={() => fillDemo(acc.email)}
                      className={`rounded-[10px] px-3 py-1.5 text-xs font-medium transition hover:opacity-85 ${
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
