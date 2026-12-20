"use client";

import { useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { isStaff, useAuth } from "@/lib/auth";
import type { Enrollment, Learner, LicenceCase, Page } from "@/lib/types";

const AVATAR_BG = ["bg-onyx text-white"];

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] ?? ""}${parts[parts.length - 1][0] ?? ""}`.toUpperCase();
}

export default function LearnersPage() {
  const { me } = useAuth();
  const canDelete = isStaff(me);
  const [q, setQ] = useState("");
  const [learners, setLearners] = useState<Page<Learner> | null>(null);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [passedIds, setPassedIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [confirmLearner, setConfirmLearner] = useState<Learner | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    setLoading(true);
    const t = setTimeout(() => {
      Promise.all([
        api<Page<Learner>>("/learners", { query: { q, limit: 200 } }),
        api<Enrollment[]>("/enrollments"),
        canDelete ? api<LicenceCase[]>("/licence/cases").catch(() => [] as LicenceCase[]) : Promise.resolve([] as LicenceCase[]),
      ])
        .then(([l, e, cases]) => {
          setLearners(l);
          setEnrollments(e);
          const passed = new Set<string>();
          for (const c of cases) {
            if (c.status === "passed" || c.attempts.some((a) => a.result === "pass")) {
              passed.add(c.learner_id);
            }
          }
          setPassedIds(passed);
          setError(null);
        })
        .catch(setError)
        .finally(() => setLoading(false));
    }, 200);
    return () => clearTimeout(t);
  }, [q, canDelete]);

  const byLearner = useMemo(() => {
    const m = new Map<string, Enrollment[]>();
    enrollments.forEach((e) => m.set(e.learner_id, [...(m.get(e.learner_id) ?? []), e]));
    return m;
  }, [enrollments]);

  async function handleDelete() {
    if (!confirmLearner) return;
    setDeleting(true);
    setError(null);
    try {
      await api<void>(`/learners/${confirmLearner.id}`, { method: "DELETE" });
      const deletedId = confirmLearner.id;
      setLearners((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.filter((x) => x.id !== deletedId),
              total: Math.max(0, prev.total - 1),
            }
          : prev,
      );
      setEnrollments((prev) => prev.filter((e) => e.learner_id !== deletedId));
      setConfirmLearner(null);
    } catch (err) {
      setError(err);
      setConfirmLearner(null);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learners
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <input
            placeholder="Search name, phone, email"
            aria-label="Search learners"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-full rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink placeholder:text-ink-muted/60 focus:border-primary focus:outline-none sm:w-72"
          />
          {learners && (
            <span className="rounded-full border border-line bg-card px-3 py-1 text-xs font-semibold text-ink-muted">
              {learners.total} learner{learners.total === 1 ? "" : "s"}
            </span>
          )}
        </div>
      </div>

      <ErrorBox error={error} />

      {loading && !learners ? (
        <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
          Loading learners…
        </div>
      ) : learners && learners.items.length === 0 ? (
        <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
          No learners match your search.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {learners?.items.map((l, idx) => {
            const ens = byLearner.get(l.id) ?? [];
            const avatarBg = AVATAR_BG[idx % AVATAR_BG.length];
            return (
              <article key={l.id} className="flex flex-col justify-between gap-4 rounded-[20px] border border-line bg-card p-5">
                <div className="space-y-3">
                  <div className="flex items-start gap-3">
                    <div
                      aria-hidden="true"
                      className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-sm font-bold ${avatarBg}`}
                    >
                      {initials(l.full_name)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <h2 className="truncate text-base font-semibold text-ink">{l.full_name}</h2>
                      <div className="truncate text-xs text-ink-muted">{l.phone}</div>
                      {l.email && <div className="truncate text-xs text-ink-muted">{l.email}</div>}
                    </div>
                    {canDelete && (
                      <button
                        type="button"
                        onClick={() => setConfirmLearner(l)}
                        aria-label={`Delete ${l.full_name}`}
                        title="Delete learner"
                        className="shrink-0 rounded-[10px] p-1.5 text-ink-muted transition-colors hover:bg-rose hover:text-ink"
                      >
                        <svg
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          className="h-4 w-4"
                          aria-hidden="true"
                        >
                          <path d="M3 6h18" />
                          <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" />
                          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                          <path d="M10 11v6" />
                          <path d="M14 11v6" />
                        </svg>
                      </button>
                    )}
                  </div>

                  {(l.requires_woman_instructor || l.prefers_woman_instructor || passedIds.has(l.id)) && (
                    <div className="flex flex-wrap gap-1.5">
                      {passedIds.has(l.id) && (
                        <span className="rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                          Passed
                        </span>
                      )}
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

                  {passedIds.has(l.id) && l.course_review_text && (
                    <div className="rounded-[12px] bg-mint/40 p-3 text-xs text-ink">
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink-muted">Course review</span>
                        {l.course_review_rating && (
                          <span className="font-semibold text-primary">
                            {"★".repeat(l.course_review_rating)}
                            {"☆".repeat(5 - l.course_review_rating)}
                          </span>
                        )}
                      </div>
                      <p className="leading-relaxed text-ink">{l.course_review_text}</p>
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
                </div>
              </article>
            );
          })}
        </div>
      )}

      {confirmLearner && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-learner-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="w-full max-w-md space-y-4 rounded-[20px] border border-line bg-card p-6 shadow-xl">
            <h2 id="delete-learner-title" className="text-lg font-semibold text-ink">
              Delete learner?
            </h2>
            <p className="text-sm leading-relaxed text-ink-muted">
              Are you sure you want to delete <span className="font-semibold text-ink">{confirmLearner.full_name}</span>?
              Their profile, course enrollments, scheduled lessons, and records will be removed across all sections.
              This cannot be undone.
            </p>
            <div className="flex justify-end gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => setConfirmLearner(null)}
                disabled={deleting}
                className="rounded-[12px] border border-line bg-cream px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-cream-dark disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleDelete}
                disabled={deleting}
                className="rounded-[12px] bg-red-700 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-800 disabled:opacity-50"
              >
                {deleting ? "Deleting…" : "Yes, delete"}
              </button>
            </div>
          </div>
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
