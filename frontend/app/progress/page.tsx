"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { istDate, istTime } from "@/lib/time";
import {
  LESSON_TYPE_LABEL,
  SKILL_LABEL,
  SKILLS,
  type Learner,
  type Page,
  type PracticeAttempt,
  type ProgressSummary,
  type RateableLesson,
  type Readiness,
  type Skill,
  type SkillRating,
} from "@/lib/types";

export default function ProgressPage() {
  return (
    <Suspense fallback={null}>
      <ProgressRouter />
    </Suspense>
  );
}

function ProgressRouter() {
  const { me } = useAuth();
  if (!me) return null;
  if (me.role === "instructor") return <InstructorRatings />;
  if (me.role === "learner") return <LearnerProgress />;
  return <StaffProgress />;
}

// =========================================================================================
// Office / owner: pick a learner
// =========================================================================================
function StaffProgress() {
  const params = useSearchParams();
  const [learners, setLearners] = useState<Learner[]>([]);
  const [learnerId, setLearnerId] = useState(params.get("learner") ?? "");
  const [summary, setSummary] = useState<ProgressSummary | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<Page<Learner>>("/learners", { query: { limit: 200 } })
      .then((p) => {
        setLearners(p.items);
        setLearnerId((cur) => cur || p.items[0]?.id || "");
      })
      .catch(setError);
  }, []);
  useEffect(() => {
    if (!learnerId) return;
    setSummary(null);
    api<ProgressSummary>(`/progress/learners/${learnerId}`).then(setSummary).catch(setError);
  }, [learnerId]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Readiness &amp; skills</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learner progress
          </h1>
        </div>
        <select
          aria-label="Select learner"
          value={learnerId}
          onChange={(e) => setLearnerId(e.target.value)}
          className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink shadow-soft focus:border-primary focus:outline-none"
        >
          {learners.map((l) => (
            <option key={l.id} value={l.id}>
              {l.full_name}
            </option>
          ))}
        </select>
      </div>
      <ErrorBox error={error} />
      {summary ? (
        <SummaryView s={summary} />
      ) : (
        <div className="rounded-[20px] bg-card p-8 text-center text-sm text-ink-muted shadow-soft">
          Loading progress…
        </div>
      )}
    </div>
  );
}

// =========================================================================================
// Learner (and parent) portal
// =========================================================================================
function LearnerProgress() {
  const [summary, setSummary] = useState<ProgressSummary | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    api<ProgressSummary>("/progress/me").then(setSummary).catch(setError);
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Learner portal</div>
        <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          My progress
        </h1>
      </div>
      <ErrorBox error={error} />
      {summary && <SummaryView s={summary} />}
      <PracticeTest onFinished={load} />
    </div>
  );
}

function SummaryView({ s }: { s: ProgressSummary }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
      <div className="space-y-5">
        <div className="rounded-[20px] bg-card p-5 shadow-soft">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Skills — mean of last 3 ratings</h2>
            <span className="rounded-full bg-cream px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
              {s.vehicle_type.replace("_", "-")} · 1 (needs work) to 5 (test standard)
            </span>
          </div>
          <SkillChart readiness={s.readiness} />
        </div>
        <RatingsTable ratings={s.ratings} />
      </div>
      <ReadinessPanel r={s.readiness} attempts={s.attempts} />
    </div>
  );
}

/** Horizontal bars, single teal/amber palette: magnitude = mean rating. Dashed line = 3.0 readiness minimum. */
function SkillChart({ readiness }: { readiness: Readiness }) {
  const rows = readiness.skills;
  const W = 560;
  const labelW = 120;
  const valueW = 44;
  const rowH = 30;
  const barH = 14;
  const plotW = W - labelW - valueW;
  const x = (v: number) => labelW + ((v - 1) / 4) * plotW;
  const H = rows.length * rowH + 22;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Skill ratings chart">
      {[1, 2, 3, 4, 5].map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={0} y2={rows.length * rowH} stroke="#E6DFD3" strokeWidth={1} />
          <text x={x(t)} y={rows.length * rowH + 15} textAnchor="middle" fontSize={11} fill="#525E58">
            {t}
          </text>
        </g>
      ))}
      <line x1={x(3)} x2={x(3)} y1={0} y2={rows.length * rowH} stroke="#1C2420" strokeWidth={1.5} strokeDasharray="4 3" />
      {rows.map((r, i) => {
        const y = i * rowH + (rowH - barH) / 2;
        const label = SKILL_LABEL[r.skill];
        const scores = r.ratings_used.map((u) => u.score).join(", ");
        return (
          <g key={r.skill}>
            <text x={labelW - 8} y={y + barH - 2} textAnchor="end" fontSize={12} fill="#1C2420">
              {label}
            </text>
            {r.mean !== null ? (
              <g>
                <title>{`${label}: mean ${r.mean.toFixed(2)} from ratings ${scores}`}</title>
                <rect x={x(1)} y={y - 6} width={plotW} height={barH + 12} fill="transparent" />
                <rect x={x(1)} y={y} width={Math.max(4, x(r.mean) - x(1))} height={barH} rx={6} fill={r.meets_minimum ? "#0E6B5C" : "#F2A81D"} />
                <text x={W - valueW + 6} y={y + barH - 2} fontSize={12} fontWeight={600} fill="#1C2420">
                  {r.mean.toFixed(1)}
                </text>
              </g>
            ) : (
              <text x={x(1) + 4} y={y + barH - 2} fontSize={11} fill="#525E58">
                not rated yet
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

function RatingsTable({ ratings }: { ratings: SkillRating[] }) {
  if (ratings.length === 0) {
    return (
      <div className="rounded-[20px] border border-dashed border-line bg-card/60 p-5 text-sm text-ink-muted">
        No instructor ratings yet.
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded-[20px] bg-card shadow-soft">
      <table className="w-full text-sm">
        <thead className="bg-cream/60 text-left text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          <tr>
            <th className="px-4 py-3">Lesson</th>
            <th className="px-4 py-3">Instructor</th>
            {SKILLS.map((k) => (
              <th key={k} className="px-2 py-3 text-center">
                {SKILL_LABEL[k]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ratings.map((r) => (
            <tr key={r.id} className="border-t border-line" title={r.comment ?? undefined}>
              <td className="whitespace-nowrap px-4 py-2.5 text-ink">{istDate(r.lesson_starts_at)}</td>
              <td className="px-4 py-2.5 text-ink">{r.instructor_name}</td>
              {SKILLS.map((k) => (
                <td key={k} className="px-2 py-2.5 text-center font-medium tabular-nums text-ink">
                  {r[k] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ReadinessPanel({ r, attempts }: { r: Readiness; attempts: ProgressSummary["attempts"] }) {
  return (
    <div className="space-y-4 rounded-[20px] bg-card p-5 text-sm shadow-soft">
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Readiness score</div>
          <div className="text-[36px] font-semibold leading-tight tabular-nums text-ink">{r.score}</div>
        </div>
        <span className={`rounded-full px-3.5 py-1 text-xs font-semibold text-ink ${r.ready_for_test ? "bg-mint" : "bg-butter"}`}>
          {r.ready_for_test ? "✓ Ready for test" : "Not ready yet"}
        </span>
      </div>
      <ul className="space-y-1.5 text-xs">
        {r.gates.map((g) => (
          <li key={g.gate} className="flex gap-2 text-ink">
            <span className={g.passed ? "font-bold text-primary" : "font-bold text-ink"}>{g.passed ? "✓" : "✗"}</span>
            <span>
              {g.rule}{" "}
              <span className="font-mono text-ink-muted">
                ({Array.isArray(g.value) ? (g.value.length ? g.value.join(", ") : "all ok") : String(g.value ?? "none")})
              </span>
            </span>
          </li>
        ))}
      </ul>
      <details className="rounded-[14px] bg-cream p-3 text-xs" open>
        <summary className="cursor-pointer font-semibold text-ink">How this was computed ({r.formula_version})</summary>
        <p className="mt-1 text-ink-muted">{r.formula}</p>
        <table className="mt-2 w-full text-ink">
          <tbody>
            {r.skills.map((s) => (
              <tr key={s.skill}>
                <td className="pr-2">{SKILL_LABEL[s.skill as Skill]}</td>
                <td className="font-mono">[{s.ratings_used.map((u) => u.score).join(", ") || "—"}]</td>
                <td className="font-mono">mean {s.mean ?? "—"}</td>
                <td className="font-mono">→ {s.normalised}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-2 font-mono text-ink">
          skill_component = {r.skill_component} × {r.weights.skills}
          <br />
          practice = best of [{r.practice.attempts_used.map((a) => a.score_percent).join(", ") || "—"}] = {r.practice.best_recent_score ?? 0}
          % → {r.practice.component} × {r.weights.practice}
          <br />
          exact = {r.exact_score} → {r.score}
        </div>
        <div className="mt-1 break-all text-ink-muted">inputs {r.inputs_hash.slice(0, 16)}…</div>
      </details>
      <div className="space-y-1">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Practice tests</div>
        {attempts.length === 0 && <p className="text-xs text-ink-muted">None yet.</p>}
        <ul className="space-y-1 text-xs text-ink">
          {attempts.map((a) => (
            <li key={a.id}>
              {istDate(a.started_at)} · {a.status === "in_progress" ? "In progress" : `${a.score_percent}% (${a.correct_count}/${a.total_questions})`}
              {a.status === "expired" && " · ran out of time"}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

// =========================================================================================
// Practice test (learner)
// =========================================================================================
function PracticeTest({ onFinished }: { onFinished: () => void }) {
  const [attempt, setAttempt] = useState<PracticeAttempt | null>(null);
  const [answers, setAnswers] = useState<(number | null)[]>([]);
  const [left, setLeft] = useState(0);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!attempt || attempt.status !== "in_progress") return;
    // Countdown anchored to the server's own numbers; the server still decides on submit.
    const started = Date.now();
    const t = setInterval(() => setLeft(Math.max(0, attempt.seconds_left - Math.floor((Date.now() - started) / 1000))), 500);
    setLeft(attempt.seconds_left);
    return () => clearInterval(t);
  }, [attempt]);

  async function start() {
    setError(null);
    setBusy(true);
    try {
      const a = await api<PracticeAttempt>("/progress/practice/attempts", { method: "POST" });
      setAttempt(a);
      setAnswers(a.questions.map(() => null));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!attempt) return;
    setBusy(true);
    try {
      const done = await api<PracticeAttempt>(`/progress/practice/attempts/${attempt.id}/submit`, { method: "POST", body: { answers } });
      setAttempt(done);
      onFinished();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const running = attempt?.status === "in_progress";
  return (
    <div className="space-y-4 rounded-[20px] bg-card p-5 text-sm shadow-soft">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-base font-semibold text-ink">Practice test — road signs &amp; rules</h2>
        {running && (
          <span className={`rounded-full px-3 py-0.5 font-mono text-xs font-semibold text-ink ${left < 60 ? "bg-rose" : "bg-butter"}`}>
            {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
          </span>
        )}
        {!running && (
          <button
            type="button"
            disabled={busy}
            onClick={start}
            className="ml-auto rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
          >
            {attempt ? "Take another test" : "Start a 10-minute test"}
          </button>
        )}
      </div>
      <ErrorBox error={error} />
      {attempt && !running && (
        <div className={`rounded-[14px] p-3.5 text-sm font-medium text-ink ${attempt.status === "expired" ? "bg-butter" : "bg-mint"}`}>
          {attempt.status === "expired"
            ? "Time ran out before you submitted, so this attempt scores 0."
            : `You scored ${attempt.score_percent}% (${attempt.correct_count}/${attempt.total_questions}).`}
        </div>
      )}
      {attempt && (
        <ol className="space-y-3">
          {attempt.questions.map((q, i) => (
            <li key={q.id} className="rounded-[16px] bg-cream/60 p-4">
              <div className="mb-2 font-semibold text-ink">
                {i + 1}. {q.prompt}
              </div>
              <div className="grid gap-1.5">
                {q.options.map((opt, j) => {
                  const chosen = running ? answers[i] === j : q.chosen_index === j;
                  const correct = !running && q.correct_index === j;
                  return (
                    <label
                      key={j}
                      className={`flex items-center gap-2 rounded-[10px] px-3 py-1.5 text-ink ${
                        correct ? "bg-mint" : chosen && !running ? "bg-rose" : "hover:bg-card/80"
                      }`}
                    >
                      <input
                        type="radio"
                        name={q.id}
                        disabled={!running}
                        checked={chosen}
                        onChange={() => setAnswers((a) => a.map((v, k) => (k === i ? j : v)))}
                        className="accent-primary"
                      />
                      <span>{opt}</span>
                      {correct && <span className="ml-auto text-xs font-semibold text-primary">✓ correct</span>}
                    </label>
                  );
                })}
              </div>
              {!running && q.explanation && <p className="mt-2 text-xs text-ink-muted">{q.explanation}</p>}
            </li>
          ))}
        </ol>
      )}
      {running && (
        <button
          type="button"
          disabled={busy}
          onClick={submit}
          className="rounded-[12px] bg-primary px-5 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
        >
          Submit answers ({answers.filter((a) => a !== null).length}/{answers.length})
        </button>
      )}
    </div>
  );
}

// =========================================================================================
// Instructor: individual learner progress reports & rate own completed lessons
// =========================================================================================
function InstructorRatings() {
  const params = useSearchParams();
  const [learners, setLearners] = useState<Learner[]>([]);
  const [learnerId, setLearnerId] = useState(params.get("learner") ?? "");
  const [lessons, setLessons] = useState<RateableLesson[]>([]);
  const [learnerRatings, setLearnerRatings] = useState<SkillRating[]>([]);
  const [selected, setSelected] = useState<RateableLesson | null>(null);
  const [scores, setScores] = useState<Partial<Record<Skill, number>>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const loadBase = useCallback(async () => {
    try {
      const [learnersPage, rateable] = await Promise.all([
        api<Page<Learner>>("/learners", { query: { limit: 200 } }),
        api<RateableLesson[]>("/progress/rateable-lessons"),
      ]);
      setLearners(learnersPage.items);
      setLessons(rateable);
      setLearnerId((cur) => cur || rateable[0]?.learner_id || learnersPage.items[0]?.id || "");
    } catch (e) {
      setError(e);
    }
  }, []);

  const loadLearnerReports = useCallback(async (lid: string) => {
    if (!lid) {
      setLearnerRatings([]);
      return;
    }
    try {
      const rows = await api<SkillRating[]>("/progress/ratings", { query: { learner_id: lid } });
      setLearnerRatings(rows);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  useEffect(() => {
    if (learnerId) loadLearnerReports(learnerId);
  }, [learnerId, loadLearnerReports]);

  async function save() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api("/progress/ratings", {
        method: "POST",
        body: { lesson_id: selected.lesson_id, ...scores, comment: comment || null },
      });
      setSelected(null);
      setScores({});
      setComment("");
      await loadBase();
      if (learnerId) await loadLearnerReports(learnerId);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const selectedLearner = learners.find((l) => l.id === learnerId) ?? null;
  const learnerLessons = lessons.filter((l) => l.learner_id === learnerId);
  const pendingForLearner = learnerLessons.filter((l) => !l.rated);
  const skills = selected ? SKILLS.filter((k) => !(selected.vehicle_type === "two_wheeler" && k === "clutch")) : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Instructor progress reports
          </div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learner progress &amp; lesson ratings
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Select an individual learner to review your progress reports for them and add a new report for a completed lesson.
          </p>
        </div>
        <select
          aria-label="Select learner"
          value={learnerId}
          onChange={(e) => {
            setLearnerId(e.target.value);
            setSelected(null);
          }}
          className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink shadow-soft focus:border-primary focus:outline-none"
        >
          {learners.map((l) => (
            <option key={l.id} value={l.id}>
              {l.full_name}
            </option>
          ))}
        </select>
      </div>

      <ErrorBox error={error} />

      <div className="grid gap-5 lg:grid-cols-[1fr_390px]">
        <div className="space-y-5">
          {/* Individual learner progress reports */}
          <section className="space-y-3 rounded-[20px] bg-card p-5 shadow-soft">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {selectedLearner ? `${selectedLearner.full_name} — Progress reports` : "Progress reports"}
                </h2>
                <p className="text-xs text-ink-muted">
                  Reports you submitted for this learner&apos;s completed lessons.
                </p>
              </div>
              {pendingForLearner.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelected(pendingForLearner[0])}
                  className="rounded-[12px] bg-primary px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-primary-hover"
                >
                  + Add progress report ({pendingForLearner.length} pending)
                </button>
              )}
            </div>

            {pendingForLearner.length > 0 && (
              <div className="rounded-[14px] border border-line bg-cream/60 p-3 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Completed lessons awaiting report
                </div>
                <div className="flex flex-wrap gap-2">
                  {pendingForLearner.map((l) => (
                    <button
                      key={l.lesson_id}
                      type="button"
                      onClick={() => setSelected(l)}
                      className={`rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors ${
                        selected?.lesson_id === l.lesson_id
                          ? "bg-primary text-white"
                          : "bg-card text-ink border border-line hover:bg-cream-dark"
                      }`}
                    >
                      {istDate(l.starts_at)} {istTime(l.starts_at)} · {LESSON_TYPE_LABEL[l.lesson_type]}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {learnerRatings.length === 0 ? (
              <div className="rounded-[14px] border border-dashed border-line p-5 text-center text-xs text-ink-muted">
                No progress reports submitted for this learner yet.
              </div>
            ) : (
              <div className="space-y-2.5">
                {learnerRatings.map((r) => (
                  <div key={r.id} className="rounded-[14px] border border-line bg-cream/40 p-3.5 text-sm space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink">
                        {istDate(r.lesson_starts_at)} {istTime(r.lesson_starts_at)}
                      </span>
                      <span className="rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                        {r.vehicle_type.replace("_", "-")}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {SKILLS.map((k) => {
                        const val = r[k];
                        if (val == null) return null;
                        return (
                          <span
                            key={k}
                            className="rounded-full bg-card px-2.5 py-0.5 text-xs font-medium text-ink border border-line"
                          >
                            {SKILL_LABEL[k]}: <strong>{val}/5</strong>
                          </span>
                        );
                      })}
                    </div>
                    {r.comment && <p className="text-xs text-ink-muted">{r.comment}</p>}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* All completed lessons taught by this instructor */}
          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-ink">All my completed lessons</h2>
            <ul className="divide-y divide-line rounded-[20px] bg-card text-sm shadow-soft">
              {lessons.length === 0 && <li className="p-5 text-ink-muted">No completed lessons yet.</li>}
              {lessons.map((l) => (
                <li key={l.lesson_id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <span className="w-44 whitespace-nowrap text-xs text-ink-muted">
                    {istDate(l.starts_at)} {istTime(l.starts_at)}
                  </span>
                  <button
                    type="button"
                    onClick={() => setLearnerId(l.learner_id)}
                    className="flex-1 text-left font-semibold text-ink hover:text-primary"
                  >
                    {l.learner_name}
                  </button>
                  <span className="rounded-full bg-cream px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
                    {LESSON_TYPE_LABEL[l.lesson_type]}
                  </span>
                  {l.rated ? (
                    <span className="rounded-full bg-mint px-2.5 py-0.5 text-xs font-semibold text-ink">Rated</span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setLearnerId(l.learner_id);
                        setSelected(l);
                      }}
                      className="rounded-[12px] bg-primary px-3 py-1 text-xs font-semibold text-white hover:bg-primary-hover"
                    >
                      Add report
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </div>

        {selected && (
          <div className="space-y-3 rounded-[20px] bg-card p-5 text-sm shadow-soft self-start sticky top-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Add progress report
                </div>
                <div className="mt-0.5 font-semibold text-ink">
                  {selected.learner_name} · {istDate(selected.starts_at)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="text-xs text-ink-muted hover:text-ink"
              >
                Close
              </button>
            </div>
            {skills.map((k) => (
              <div key={k} className="flex items-center justify-between">
                <span className="text-ink">{SKILL_LABEL[k]}</span>
                <div className="flex gap-1">
                  {[1, 2, 3, 4, 5].map((v) => (
                    <button
                      key={v}
                      type="button"
                      onClick={() => setScores((s) => ({ ...s, [k]: s[k] === v ? undefined : v }))}
                      className={`h-8 w-8 rounded-[10px] text-xs font-semibold transition-colors ${
                        scores[k] === v ? "bg-primary text-white" : "bg-cream text-ink hover:bg-cream-dark"
                      }`}
                    >
                      {v}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            <textarea
              placeholder="Progress notes / feedback for the learner (optional)"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              className="w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
            />
            <button
              type="button"
              disabled={busy}
              onClick={save}
              className="w-full rounded-[12px] bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
            >
              {busy ? "Saving…" : "Save progress report"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
