"use client";

import { useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import type { Enrollment, Learner, Page } from "@/lib/types";

export default function LearnersPage() {
  const [q, setQ] = useState("");
  const [learners, setLearners] = useState<Page<Learner> | null>(null);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      Promise.all([api<Page<Learner>>("/learners", { query: { q, limit: 200 } }), api<Enrollment[]>("/enrollments")])
        .then(([l, e]) => {
          setLearners(l);
          setEnrollments(e);
          setError(null);
        })
        .catch(setError);
    }, 200);
    return () => clearTimeout(t);
  }, [q]);

  const byLearner = useMemo(() => {
    const m = new Map<string, Enrollment[]>();
    enrollments.forEach((e) => m.set(e.learner_id, [...(m.get(e.learner_id) ?? []), e]));
    return m;
  }, [enrollments]);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-semibold">Learners</h1>
        <input
          placeholder="Search name, phone, email"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="w-72 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
        />
        {learners && <span className="text-sm text-slate-500">{learners.total} learners</span>}
      </div>
      <ErrorBox error={error} />
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Learner</th>
              <th className="px-3 py-2">Phone</th>
              <th className="px-3 py-2">Instructor rule</th>
              <th className="px-3 py-2">Course</th>
              <th className="px-3 py-2 w-72">Lesson countdown</th>
            </tr>
          </thead>
          <tbody>
            {learners?.items.map((l) => {
              const ens = byLearner.get(l.id) ?? [];
              return (
                <tr key={l.id} className="border-t border-slate-100 align-top">
                  <td className="px-3 py-2">
                    <div className="font-medium">{l.full_name}</div>
                    <div className="text-xs text-slate-500">{l.email}</div>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">{l.phone}</td>
                  <td className="px-3 py-2">
                    {l.requires_woman_instructor ? (
                      <span className="rounded bg-rose-100 px-1.5 py-0.5 text-xs font-semibold text-rose-800">Woman required</span>
                    ) : l.prefers_woman_instructor ? (
                      <span className="rounded bg-violet-100 px-1.5 py-0.5 text-xs text-violet-800">Prefers woman</span>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    {ens.map((e) => (
                      <div key={e.id}>
                        {e.course.name}
                        <span className="text-xs text-slate-500"> · {e.course.price_display}</span>
                      </div>
                    ))}
                  </td>
                  <td className="px-3 py-2">
                    {ens.map((e) => (
                      <Countdown key={e.id} e={e} />
                    ))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Countdown({ e }: { e: Enrollment }) {
  if (e.lessons_included === null) return <div className="text-xs text-slate-600">{e.countdown_display}</div>;
  const pct = (n: number) => `${(100 * n) / e.lessons_included!}%`;
  return (
    <div>
      <div className="flex h-2 overflow-hidden rounded bg-slate-100" title={e.countdown_display}>
        <div className="bg-emerald-500" style={{ width: pct(e.lessons_consumed) }} />
        <div className="bg-brand-500" style={{ width: pct(e.lessons_reserved) }} />
      </div>
      <div className="mt-1 text-xs text-slate-600">
        {e.countdown_display}
        {e.lessons_remaining === 0 && <b className="ml-1 text-amber-700">· extras now ₹450</b>}
      </div>
    </div>
  );
}
