"use client";

import { useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { istDate, istTime } from "@/lib/time";
import type { AffectedLesson, Candidate } from "@/lib/types";

/**
 * One affected lesson with its replacement options. Every option was planned by the scheduling
 * engine; clicking one re-checks everything server-side (and the database decides any race), so a
 * stale suggestion fails with the real reason instead of double-booking.
 */
export function ReassignCard({
  lesson,
  show,
  reason,
  onDone,
}: {
  lesson: AffectedLesson;
  show: "vehicles" | "instructors" | "both";
  reason: string;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState<string | null>(null);

  async function reassign(kind: "vehicle_id" | "instructor_id", c: Candidate) {
    setBusy(c.id);
    setError(null);
    try {
      await api(`/fleet/lessons/${lesson.lesson_id}/reassign`, { method: "POST", body: { [kind]: c.id, reason } });
      setDone(c.label);
      onDone();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  const lists: { title: string; kind: "vehicle_id" | "instructor_id"; items: Candidate[] }[] = [];
  if ((show === "vehicles" || show === "both") && lesson.vehicle_id) {
    lists.push({ title: "Replacement vehicle", kind: "vehicle_id", items: lesson.vehicles });
  }
  if (show === "instructors" || show === "both") {
    lists.push({ title: "Replacement instructor", kind: "instructor_id", items: lesson.instructors });
  }
  const anyOk = lists.some((l) => l.items.some((c) => c.ok));

  return (
    <div className="rounded-[16px] border border-line bg-cream/40 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-ink">
            {istDate(lesson.starts_at)} · {istTime(lesson.starts_at)} — {lesson.learner_name}
          </div>
          <div className="mt-0.5 text-xs text-ink-muted">
            {lesson.instructor_name}
            {lesson.vehicle_registration && ` · ${lesson.vehicle_registration}`}
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {lesson.requires_woman_instructor && (
            <span className="rounded-full bg-lavender px-2.5 py-0.5 text-[11px] font-semibold text-ink">
              Woman instructor required
            </span>
          )}
          {done ? (
            <span className="rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold text-ink">Moved to {done}</span>
          ) : !anyOk ? (
            <span className="rounded-full bg-rose px-2.5 py-0.5 text-[11px] font-semibold text-ink">
              No free replacement · escalated
            </span>
          ) : null}
        </div>
      </div>
      {!done && (
        <div className={`mt-3 grid gap-3 ${lists.length > 1 ? "sm:grid-cols-2" : ""}`}>
          {lists.map((list) => (
            <div key={list.kind}>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">{list.title}</div>
              <ul className="mt-1.5 space-y-1.5">
                {list.items.length === 0 && <li className="text-xs text-ink-muted">No candidates of this type.</li>}
                {list.items.map((c) => (
                  <li key={c.id} className="flex items-center justify-between gap-2 rounded-[12px] bg-card px-3 py-2 shadow-soft">
                    <div className="min-w-0">
                      <div className={`truncate text-xs font-semibold ${c.ok ? "text-ink" : "text-ink-muted"}`}>{c.label}</div>
                      {!c.ok && (
                        <div className="truncate text-[11px] text-ink-muted" title={c.reason ?? undefined}>
                          {c.reason ?? c.reason_code}
                        </div>
                      )}
                    </div>
                    {c.ok ? (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => reassign(list.kind, c)}
                        className="shrink-0 rounded-[10px] bg-primary px-3 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
                      >
                        {busy === c.id ? "Checking…" : "Reassign"}
                      </button>
                    ) : (
                      <span className="shrink-0 rounded-full bg-cream-dark px-2 py-0.5 text-[10px] font-semibold text-ink-muted">
                        unavailable
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      <div className="mt-2">
        <ErrorBox error={error} />
      </div>
    </div>
  );
}
