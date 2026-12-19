"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { InstructorPayRow, OwnerDashboard } from "@/lib/types";

function fmtInr(paise: number): string {
  const neg = paise < 0;
  const abs = Math.abs(paise);
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  return `${neg ? "-" : ""}₹${whole.toLocaleString("en-IN")}.${String(frac).padStart(2, "0")}`;
}

export default function DashboardPage() {
  const { me } = useAuth();
  const [period, setPeriod] = useState<"today" | "week" | "month">("month");
  const [dash, setDash] = useState<OwnerDashboard | null>(null);
  const [payRows, setPayRows] = useState<InstructorPayRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [d, p] = await Promise.all([
        api<OwnerDashboard>("/money/dashboard", { query: { period } }),
        api<InstructorPayRow[]>("/money/instructor-pay"),
      ]);
      setDash(d);
      setPayRows(p);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    if (me?.role === "owner") load();
  }, [me, load]);

  if (!me) return null;
  if (me.role !== "owner") {
    return (
      <div className="rounded-[20px] bg-card p-6 text-sm text-ink-muted shadow-soft">
        The owner dashboard is restricted to the school owner.
      </div>
    );
  }

  const maxCourseRev = Math.max(1, ...(dash?.income_by_course.map((c) => c.revenue_paise) ?? [1]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Owner analytics · {dash ? `${dash.period_start_ist} to ${dash.period_end_ist} IST` : "IST boundaries"}
          </div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            School dashboard
          </h1>
        </div>
        <div className="flex items-center gap-1 rounded-full bg-card p-1 shadow-soft">
          {(["today", "week", "month"] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setPeriod(p)}
              className={`rounded-full px-4 py-1.5 text-xs font-semibold capitalize transition-colors ${
                period === p ? "bg-primary text-white" : "text-ink-muted hover:text-ink"
              }`}
            >
              {p}
            </button>
          ))}
        </div>
      </div>

      <ErrorBox error={error} />

      {loading && !dash ? (
        <div className="rounded-[20px] bg-card p-8 text-center text-sm text-ink-muted shadow-soft">
          Loading dashboard…
        </div>
      ) : (
        dash && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <StatCard
                label="School revenue (excl. govt)"
                value={fmtInr(dash.total_revenue_paise)}
                hint={`Govt pass-through excluded: ${fmtInr(dash.govt_fee_excluded_paise)}`}
                squareBg="bg-mint"
              />
              <StatCard
                label="Balance due total"
                value={fmtInr(dash.balance_due_total_paise)}
                hint="Across active enrollments"
                squareBg="bg-butter"
              />
              <StatCard
                label="Extra-lesson income"
                value={fmtInr(dash.extra_lesson_income_paise)}
                hint="Derived from extra lessons in period"
                squareBg="bg-peach"
              />
              <StatCard
                label="Instructor pay due"
                value={fmtInr(dash.instructor_pay_due_paise)}
                hint="Completed lessons in period"
                squareBg="bg-lavender"
              />
              <StatCard
                label="First-attempt pass rate"
                value={`${dash.first_attempt_pass_rate_percent}%`}
                hint={`${dash.first_attempt_passed} passed of ${dash.first_attempt_total} first attempts`}
                squareBg="bg-sky"
              />
              <StatCard
                label="Enquiry conversion rate"
                value={`${dash.enquiry_conversion_rate_percent}%`}
                hint={`${dash.enquiries_converted} enrolled of ${dash.enquiries_total} enquiries`}
                squareBg="bg-mint"
              />
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <div className="rounded-[20px] bg-card p-6 shadow-soft">
                <div className="mb-4">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Teal &amp; amber · excl. govt fees</div>
                  <h2 className="mt-0.5 text-base font-semibold text-ink">Income by course</h2>
                </div>
                {dash.income_by_course.length === 0 ? (
                  <p className="rounded-[14px] bg-cream/60 p-4 text-xs text-ink-muted">No course revenue recorded in this period.</p>
                ) : (
                  <div className="space-y-4">
                    {dash.income_by_course.map((c, idx) => {
                      const pct = Math.max(4, Math.round((100 * c.revenue_paise) / maxCourseRev));
                      return (
                        <div key={c.course_id} className="space-y-1.5">
                          <div className="flex items-baseline justify-between gap-2 text-sm">
                            <span className="font-medium text-ink">{c.course_name}</span>
                            <span className="font-semibold tabular-nums text-ink">{c.revenue_display}</span>
                          </div>
                          <div className="h-3 overflow-hidden rounded-full bg-cream-dark">
                            <div
                              className={`h-full rounded-full ${idx % 2 === 0 ? "bg-primary" : "bg-accent"}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <div className="text-[11px] text-ink-muted">
                            Net {fmtInr(c.net_revenue_paise)} · GST {fmtInr(c.gst_paise)}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="rounded-[20px] bg-card p-6 shadow-soft">
                <div className="mb-4">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Traceable to lesson IDs</div>
                  <h2 className="mt-0.5 text-base font-semibold text-ink">Instructor pay summary (all completed)</h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="border-b border-line text-left text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      <tr>
                        <th className="py-2 pr-3">Instructor</th>
                        <th className="py-2 pr-3 text-right">Lessons</th>
                        <th className="py-2 pr-3 text-right">Rate</th>
                        <th className="py-2 text-right">Payable</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {payRows.map((r) => (
                        <tr key={r.instructor_id} title={`Lesson IDs: ${r.lesson_ids.join(", ") || "none"}`}>
                          <td className="py-2.5 pr-3 font-medium text-ink">{r.instructor_name}</td>
                          <td className="py-2.5 pr-3 text-right tabular-nums text-ink-muted">{r.payable_lesson_count}</td>
                          <td className="py-2.5 pr-3 text-right tabular-nums text-ink-muted">{fmtInr(r.rate_per_lesson_paise)}</td>
                          <td className="py-2.5 text-right font-semibold tabular-nums text-ink">{r.total_pay_display}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )
      )}
    </div>
  );
}

function StatCard({ label, value, hint, squareBg }: { label: string; value: string; hint: string; squareBg: string }) {
  return (
    <div className="rounded-[20px] bg-card p-5 shadow-soft">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">{label}</div>
          <div className="mt-2 text-[32px] font-semibold leading-none tracking-tight tabular-nums text-ink">{value}</div>
        </div>
        <div aria-hidden="true" className={`h-10 w-10 shrink-0 rounded-[12px] ${squareBg}`} />
      </div>
      <div className="mt-3 text-xs text-ink-muted">{hint}</div>
    </div>
  );
}
