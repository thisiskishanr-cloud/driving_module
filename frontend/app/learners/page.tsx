"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Enrollment, Learner, Page } from "@/lib/types";

const AVATAR_BG = ["bg-mint", "bg-sky", "bg-lavender", "bg-butter", "bg-peach"];

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] ?? ""}${parts[parts.length - 1][0] ?? ""}`.toUpperCase();
}

export default function LearnersPage() {
  const { me } = useAuth();
  const [q, setQ] = useState("");
  const [learners, setLearners] = useState<Page<Learner> | null>(null);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const t = setTimeout(() => {
      Promise.all([api<Page<Learner>>("/learners", { query: { q, limit: 200 } }), api<Enrollment[]>("/enrollments")])
        .then(([l, e]) => {
          setLearners(l);
          setEnrollments(e);
          setError(null);
        })
        .catch(setError)
        .finally(() => setLoading(false));
    }, 200);
    return () => clearTimeout(t);
  }, [q]);

  const byLearner = useMemo(() => {
    const m = new Map<string, Enrollment[]>();
    enrollments.forEach((e) => m.set(e.learner_id, [...(m.get(e.learner_id) ?? []), e]));
    return m;
  }, [enrollments]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Directory</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learners
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <input
            placeholder="Search name, phone, email"
            aria-label="Search learners"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-full rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink shadow-soft placeholder:text-ink-muted/60 focus:border-primary focus:outline-none sm:w-72"
          />
          {learners && (
            <span className="rounded-full bg-butter px-3 py-1 text-xs font-semibold text-ink">
              {learners.total} learner{learners.total === 1 ? "" : "s"}
            </span>
          )}
        </div>
      </div>

      <ErrorBox error={error} />

      {loading && !learners ? (
        <div className="rounded-[20px] bg-card p-8 text-center text-sm text-ink-muted shadow-soft">
          Loading learners…
        </div>
      ) : learners && learners.items.length === 0 ? (
        <div className="rounded-[20px] border border-dashed border-line bg-card/60 p-8 text-center text-sm text-ink-muted">
          No learners match your search.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {learners?.items.map((l, idx) => {
            const ens = byLearner.get(l.id) ?? [];
            const avatarBg = AVATAR_BG[idx % AVATAR_BG.length];
            return (
              <article key={l.id} className="flex flex-col justify-between gap-4 rounded-[20px] bg-card p-5 shadow-soft">
                <div className="space-y-3">
                  <div className="flex items-start gap-3">
                    <div
                      aria-hidden="true"
                      className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-sm font-bold text-ink ${avatarBg}`}
                    >
                      {initials(l.full_name)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <h2 className="truncate text-base font-semibold text-ink">{l.full_name}</h2>
                      <div className="truncate text-xs text-ink-muted">{l.phone}</div>
                      {l.email && <div className="truncate text-xs text-ink-muted">{l.email}</div>}
                    </div>
                  </div>

                  {(l.requires_woman_instructor || l.prefers_woman_instructor) && (
                    <div className="flex flex-wrap gap-1.5">
                      {l.requires_woman_instructor && (
                        <span className="rounded-full bg-rose px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                          Woman instructor required
                        </span>
                      )}
                      {!l.requires_woman_instructor && l.prefers_woman_instructor && (
                        <span className="rounded-full bg-lavender px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                          Prefers woman instructor
                        </span>
                      )}
                    </div>
                  )}
                </div>

                <div className="space-y-3 border-t border-line pt-3">
                  {ens.length === 0 ? (
                    <div className="text-xs text-ink-muted">No active course enrollment</div>
                  ) : (
                    ens.map((e) => (
                      <div key={e.id} className="space-y-1.5">
                        <div className="flex items-baseline justify-between gap-2 text-xs">
                          <span className="font-semibold text-ink">{e.course.name}</span>
                          <span className="text-ink-muted">{e.course.price_display}</span>
                        </div>
                        <Countdown e={e} />
                      </div>
                    ))
                  )}
                  {me?.role !== "owner" && (
                    <div className="pt-1">
                      <Link
                        href={`/progress?learner=${l.id}`}
                        className="inline-flex items-center rounded-[10px] border border-line bg-cream/60 px-3 py-1.5 text-xs font-semibold text-ink transition-colors hover:bg-cream-dark"
                      >
                        {me?.role === "instructor" ? "Add / view progress report" : "View progress report"}
                      </Link>
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Countdown({ e }: { e: Enrollment }) {
  if (e.lessons_included === null) {
    return <div className="text-xs text-ink-muted">{e.countdown_display}</div>;
  }
  const used = Math.min(e.lessons_consumed + e.lessons_reserved, e.lessons_included);
  return (
    <div className="space-y-1.5">
      <progress
        className="fg-progress"
        value={used}
        max={e.lessons_included}
        aria-label={`${e.course.name} lesson countdown: ${e.countdown_display}`}
      />
      <div className="flex flex-wrap items-center justify-between gap-1.5 text-xs text-ink-muted">
        <span>{e.countdown_display}</span>
        {e.lessons_remaining === 0 && (
          <span className="rounded-full bg-peach px-2 py-0.5 text-[11px] font-semibold text-ink">
            Extras now ₹450
          </span>
        )}
      </div>
    </div>
  );
}
