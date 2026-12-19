"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { istDate, istTime } from "@/lib/time";
import {
  LESSON_TYPE_LABEL,
  REPORT_SKILL_LEVELS,
  REPORT_SKILLS,
  SKILL_LABEL,
  SKILLS,
  type Learner,
  type LearnerReport,
  type Page,
  type PracticeAttempt,
  type ProgressSummary,
  type RateableLesson,
  type Readiness,
  type ReportSkillKey,
  type ReportSkillLevel,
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
  if (me.role === "owner") {
    return (
      <div className="rounded-[20px] bg-card p-6 text-sm text-ink-muted shadow-soft">
        Individual learner progress is not shown in the Owner view.
      </div>
    );
  }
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
  const loadSummary = useCallback(() => {
    if (!learnerId) return;
    api<ProgressSummary>(`/progress/learners/${learnerId}`).then(setSummary).catch(setError);
  }, [learnerId]);

  useEffect(() => {
    if (!learnerId) return;
    setSummary(null);
    loadSummary();
  }, [learnerId, loadSummary]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Readiness &amp; skills</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learner progress
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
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
          <button
            type="button"
            onClick={loadSummary}
            className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white shadow-soft hover:bg-primary-hover"
          >
            Refresh
          </button>
        </div>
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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Learner portal</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            My progress
          </h1>
        </div>
        <button
          type="button"
          onClick={load}
          className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white shadow-soft hover:bg-primary-hover"
        >
          Refresh
        </button>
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
        <SubmittedReportsList reports={s.reports ?? []} />
      </div>
      <ReadinessPanel r={s.readiness} attempts={s.attempts} />
    </div>
  );
}

function SubmittedReportsList({ reports }: { reports: LearnerReport[] }) {
  return (
    <div className="rounded-[20px] bg-card p-5 shadow-soft space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">Instructor Learner Reports</h2>
        <span className="text-xs text-ink-muted">{reports.length} report{reports.length === 1 ? "" : "s"}</span>
      </div>
      {reports.length === 0 ? (
        <p className="text-xs text-ink-muted">No instructor learner reports submitted yet.</p>
      ) : (
        <div className="space-y-3">
          {reports.map((r) => (
            <div key={r.id} className="rounded-[14px] border border-line bg-cream/30 p-3.5 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-ink">
                    {r.lesson_date ? r.lesson_date : istDate(r.created_at)}
                  </span>
                  {r.lesson_type && (
                    <span className="rounded-full bg-cream px-2 py-0.5 text-[11px] font-medium text-ink-muted">
                      {LESSON_TYPE_LABEL[r.lesson_type as keyof typeof LESSON_TYPE_LABEL] ?? r.lesson_type}
                    </span>
                  )}
                  {r.overall_rating != null && (
                    <span className="rounded-full bg-sky px-2 py-0.5 text-[11px] font-semibold text-ink">
                      Overall: {r.overall_rating}/5
                    </span>
                  )}
                  {r.learning_progress && (
                    <span className="rounded-full bg-mint px-2 py-0.5 text-[11px] font-semibold text-ink">
                      {r.learning_progress}
                    </span>
                  )}
                </div>
                <span className="text-ink-muted">
                  {r.submitted_at ? `Submitted ${istDate(r.submitted_at)}` : istDate(r.updated_at)} · {r.instructor_name}
                </span>
              </div>
              {Object.keys(r.skill_assessments ?? {}).length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {REPORT_SKILLS.map((sk) => {
                    const val = r.skill_assessments[sk.key];
                    if (!val) return null;
                    const label = REPORT_SKILL_LEVELS.find((l) => l.value === val)?.label ?? val;
                    return (
                      <span key={sk.key} className="rounded-full border border-line bg-card px-2 py-0.5">
                        {sk.label}: <strong>{label}</strong>
                      </span>
                    );
                  })}
                </div>
              )}
              {r.strengths && <div><strong>Performed well:</strong> {r.strengths}</div>}
              {r.improvement_areas && <div><strong>Needs improvement:</strong> {r.improvement_areas}</div>}
              {r.observed_difficulties && <div><strong>Observed difficulties:</strong> {r.observed_difficulties}</div>}
              {r.additional_practice_skills && <div><strong>Additional practice:</strong> {r.additional_practice_skills}</div>}
              {r.next_lesson_recommendations && <div><strong>Next lesson:</strong> {r.next_lesson_recommendations}</div>}
              {r.instructor_remarks && <div><strong>Remarks:</strong> {r.instructor_remarks}</div>}
            </div>
          ))}
        </div>
      )}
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
  const { me } = useAuth();
  const params = useSearchParams();
  const [learners, setLearners] = useState<Learner[]>([]);
  const [learnerId, setLearnerId] = useState(params.get("learner") ?? "");
  const [lessons, setLessons] = useState<RateableLesson[]>([]);
  const [learnerRatings, setLearnerRatings] = useState<SkillRating[]>([]);
  const [learnerReadiness, setLearnerReadiness] = useState<Readiness | null>(null);
  const [selected, setSelected] = useState<RateableLesson | null>(null);
  const [scores, setScores] = useState<Partial<Record<Skill, number>>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  // Learner Reports state
  const [reports, setReports] = useState<LearnerReport[]>([]);
  const [viewingReport, setViewingReport] = useState<LearnerReport | null>(null);
  const [editingReportId, setEditingReportId] = useState<string | null>(null);
  const [showReportForm, setShowReportForm] = useState(false);
  const [reportLessonId, setReportLessonId] = useState("");
  const [reportLessonDate, setReportLessonDate] = useState("");
  const [reportLessonType, setReportLessonType] = useState("on_road");
  const [reportSkills, setReportSkills] = useState<Partial<Record<ReportSkillKey, ReportSkillLevel>>>({});
  const [strengths, setStrengths] = useState("");
  const [improvementAreas, setImprovementAreas] = useState("");
  const [observedDifficulties, setObservedDifficulties] = useState("");
  const [additionalPracticeSkills, setAdditionalPracticeSkills] = useState("");
  const [nextLessonRecommendations, setNextLessonRecommendations] = useState("");
  const [overallRating, setOverallRating] = useState<number | null>(null);
  const [learningProgress, setLearningProgress] = useState("On track");
  const [instructorRemarks, setInstructorRemarks] = useState("");
  const [reportSuccess, setReportSuccess] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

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
      setReports([]);
      setLearnerReadiness(null);
      return;
    }
    const [ratingsRes, reportsRes, readinessRes] = await Promise.allSettled([
      api<SkillRating[]>("/progress/ratings", { query: { learner_id: lid } }),
      api<LearnerReport[]>(`/progress/learners/${lid}/reports`),
      api<Readiness>(`/progress/instructor/learners/${lid}/readiness`),
    ]);
    if (ratingsRes.status === "fulfilled") setLearnerRatings(ratingsRes.value);
    else setError(ratingsRes.reason);
    if (reportsRes.status === "fulfilled") setReports(reportsRes.value);
    else setError(reportsRes.reason);
    if (readinessRes.status === "fulfilled") setLearnerReadiness(readinessRes.value);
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
      setReportSuccess("Lesson progress rating saved.");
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

  function resetReportForm() {
    setEditingReportId(null);
    setReportLessonId("");
    setReportLessonDate("");
    setReportLessonType("on_road");
    setReportSkills({});
    setStrengths("");
    setImprovementAreas("");
    setObservedDifficulties("");
    setAdditionalPracticeSkills("");
    setNextLessonRecommendations("");
    setOverallRating(null);
    setLearningProgress("On track");
    setInstructorRemarks("");
  }

  function openNewReport() {
    resetReportForm();
    const latest = learnerLessons[0];
    if (latest) {
      setReportLessonId(latest.lesson_id);
      setReportLessonDate(latest.starts_at_local.slice(0, 10));
      setReportLessonType(latest.lesson_type);
    }
    setViewingReport(null);
    setShowReportForm(true);
    setReportSuccess(null);
  }

  function openEditDraft(r: LearnerReport) {
    setEditingReportId(r.id);
    setReportLessonId(r.lesson_id ?? "");
    setReportLessonDate(r.lesson_date ?? "");
    setReportLessonType(r.lesson_type ?? "on_road");
    setReportSkills(r.skill_assessments ?? {});
    setStrengths(r.strengths ?? "");
    setImprovementAreas(r.improvement_areas ?? "");
    setObservedDifficulties(r.observed_difficulties ?? "");
    setAdditionalPracticeSkills(r.additional_practice_skills ?? "");
    setNextLessonRecommendations(r.next_lesson_recommendations ?? "");
    setOverallRating(r.overall_rating);
    setLearningProgress(r.learning_progress ?? "On track");
    setInstructorRemarks(r.instructor_remarks ?? "");
    setViewingReport(null);
    setShowReportForm(true);
    setReportSuccess(null);
  }

  function onSelectReportLesson(lid: string) {
    setReportLessonId(lid);
    const match = learnerLessons.find((l) => l.lesson_id === lid);
    if (match) {
      setReportLessonDate(match.starts_at_local.slice(0, 10));
      setReportLessonType(match.lesson_type);
    }
  }

  async function saveReport(targetStatus: "draft" | "submitted") {
    if (!learnerId) return;
    setReportBusy(true);
    setError(null);
    setReportSuccess(null);
    try {
      const payload = {
        lesson_id: reportLessonId || null,
        lesson_date: reportLessonDate || null,
        lesson_type: reportLessonType || null,
        skill_assessments: reportSkills,
        strengths: strengths || null,
        improvement_areas: improvementAreas || null,
        observed_difficulties: observedDifficulties || null,
        additional_practice_skills: additionalPracticeSkills || null,
        next_lesson_recommendations: nextLessonRecommendations || null,
        overall_rating: overallRating,
        learning_progress: learningProgress || null,
        instructor_remarks: instructorRemarks || null,
      };
      let savedReport: LearnerReport;
      if (editingReportId) {
        savedReport = await api<LearnerReport>(`/progress/reports/${editingReportId}`, {
          method: "PATCH",
          body: payload,
        });
        if (targetStatus === "submitted") {
          savedReport = await api<LearnerReport>(`/progress/reports/${editingReportId}/submit`, { method: "POST" });
        }
        setReports((prev) => prev.map((r) => (r.id === savedReport.id ? savedReport : r)));
      } else {
        savedReport = await api<LearnerReport>("/progress/reports", {
          method: "POST",
          body: { learner_id: learnerId, ...payload, report_status: targetStatus },
        });
        setReports((prev) => [savedReport, ...prev.filter((r) => r.id !== savedReport.id)]);
      }
      setShowReportForm(false);
      resetReportForm();
      setReportSuccess(targetStatus === "submitted" ? "Learner report submitted." : "Draft report saved.");
      await loadLearnerReports(learnerId);
    } catch (e) {
      setError(e);
    } finally {
      setReportBusy(false);
    }
  }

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

      {learnerReadiness && (
        <section className="rounded-[20px] bg-card p-5 shadow-soft">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Readiness score ({learnerReadiness.vehicle_type.replace("_", "-")})
              </div>
              <div className="mt-1 flex items-baseline gap-2.5">
                <span className="text-3xl font-bold text-ink">{learnerReadiness.score}/100</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    learnerReadiness.ready_for_test ? "bg-mint text-ink" : "bg-butter text-ink"
                  }`}
                >
                  {learnerReadiness.ready_for_test ? "Ready for test" : "In progress"}
                </span>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {learnerReadiness.skills.map((sk) => (
                <span
                  key={sk.skill}
                  className={`rounded-full border px-2.5 py-1 text-xs font-medium ${
                    sk.meets_minimum
                      ? "border-emerald-200 bg-mint/50 text-ink"
                      : "border-line bg-cream text-ink-muted"
                  }`}
                >
                  {SKILL_LABEL[sk.skill]}: <strong>{sk.mean !== null ? `${sk.mean}/5` : "—"}</strong>
                </span>
              ))}
            </div>
          </div>
        </section>
      )}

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

            {learnerRatings.length === 0 && reports.length === 0 ? (
              <div className="rounded-[14px] border border-dashed border-line p-5 text-center text-xs text-ink-muted">
                No progress reports submitted for this learner yet.
              </div>
            ) : (
              <div className="space-y-2.5">
                {reports.map((r) => (
                  <div key={`rep-${r.id}`} className="rounded-[14px] border border-line bg-cream/40 p-3.5 text-sm space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-ink">
                        {r.lesson_date ? r.lesson_date : istDate(r.created_at)} · Learner Report
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-ink ${
                            r.report_status === "submitted" ? "bg-mint" : "bg-butter"
                          }`}
                        >
                          {r.report_status === "submitted" ? "Submitted" : "Draft"}
                        </span>
                        {r.overall_rating != null && (
                          <span className="rounded-full bg-sky px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                            Overall: {r.overall_rating}/5
                          </span>
                        )}
                      </div>
                    </div>
                    {r.instructor_remarks && <p className="text-xs text-ink-muted">{r.instructor_remarks}</p>}
                  </div>
                ))}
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

      {/* =================================================================================
          Learner Reports section
         ================================================================================= */}
      <section className="space-y-4 rounded-[20px] bg-card p-5 shadow-soft">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Learner Reports
            </div>
            <h2 className="mt-0.5 text-lg font-semibold text-ink">
              {selectedLearner ? `Learner Reports — ${selectedLearner.full_name}` : "Learner Reports"}
            </h2>
            <p className="text-xs text-ink-muted">
              Create, save drafts, and submit detailed driving progress reports for your learners.
            </p>
          </div>
          {learnerId && (
            <button
              type="button"
              onClick={openNewReport}
              className="rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
            >
              + New Learner Report
            </button>
          )}
        </div>

        {reportSuccess && (
          <div className="rounded-[12px] border border-emerald-200 bg-mint/60 px-3.5 py-2 text-xs font-medium text-ink">
            {reportSuccess}
          </div>
        )}

        {showReportForm && (
          <div className="space-y-5 rounded-[16px] border border-line bg-cream/40 p-4 sm:p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">
                {editingReportId ? "Edit Draft Report" : "Create Learner Report"}
              </h3>
              <button
                type="button"
                onClick={() => {
                  setShowReportForm(false);
                  resetReportForm();
                }}
                className="text-xs text-ink-muted hover:text-ink"
              >
                Cancel
              </button>
            </div>

            {/* Learner Information */}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label className="block text-xs font-medium text-ink-muted">Learner</label>
                <input
                  readOnly
                  value={selectedLearner?.full_name ?? ""}
                  className="mt-1 w-full rounded-[10px] border border-line bg-cream px-3 py-1.5 text-sm text-ink"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-muted">Instructor</label>
                <input
                  readOnly
                  value={me?.full_name ?? ""}
                  className="mt-1 w-full rounded-[10px] border border-line bg-cream px-3 py-1.5 text-sm text-ink"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-muted">Completed lesson (optional)</label>
                <select
                  value={reportLessonId}
                  onChange={(e) => onSelectReportLesson(e.target.value)}
                  className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-1.5 text-sm text-ink"
                >
                  <option value="">— No linked lesson —</option>
                  {learnerLessons.map((l) => (
                    <option key={l.lesson_id} value={l.lesson_id}>
                      {istDate(l.starts_at)} {istTime(l.starts_at)} · {LESSON_TYPE_LABEL[l.lesson_type]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-ink-muted">Lesson date</label>
                  <input
                    type="date"
                    value={reportLessonDate}
                    onChange={(e) => setReportLessonDate(e.target.value)}
                    className="mt-1 w-full rounded-[10px] border border-line bg-card px-2.5 py-1.5 text-sm text-ink"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-muted">Lesson type</label>
                  <select
                    value={reportLessonType}
                    onChange={(e) => setReportLessonType(e.target.value)}
                    className="mt-1 w-full rounded-[10px] border border-line bg-card px-2 py-1.5 text-sm text-ink"
                  >
                    <option value="on_road">On-road</option>
                    <option value="simulator">Simulator</option>
                    <option value="theory">Theory</option>
                    <option value="driving_test">RTO test</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Driving Skills Assessment */}
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Driving Skills Assessment
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {REPORT_SKILLS.map((sk) => (
                  <div key={sk.key} className="rounded-[12px] border border-line bg-card p-2.5 space-y-1.5">
                    <div className="text-xs font-semibold text-ink">{sk.label}</div>
                    <div className="grid grid-cols-2 gap-1">
                      {REPORT_SKILL_LEVELS.map((lvl) => {
                        const active = reportSkills[sk.key] === lvl.value;
                        return (
                          <button
                            key={lvl.value}
                            type="button"
                            onClick={() =>
                              setReportSkills((prev) => ({
                                ...prev,
                                [sk.key]: prev[sk.key] === lvl.value ? undefined : lvl.value,
                              }))
                            }
                            className={`rounded-[8px] px-2 py-1 text-[11px] font-medium transition-colors ${
                              active ? "bg-primary text-white" : "bg-cream text-ink hover:bg-cream-dark"
                            }`}
                          >
                            {lvl.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Instructor Feedback */}
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Instructor Feedback
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <textarea
                  rows={2}
                  placeholder="What the learner performed well"
                  value={strengths}
                  onChange={(e) => setStrengths(e.target.value)}
                  className="w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                />
                <textarea
                  rows={2}
                  placeholder="Areas that need improvement"
                  value={improvementAreas}
                  onChange={(e) => setImprovementAreas(e.target.value)}
                  className="w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                />
                <textarea
                  rows={2}
                  placeholder="Mistakes or difficulties observed"
                  value={observedDifficulties}
                  onChange={(e) => setObservedDifficulties(e.target.value)}
                  className="w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                />
                <textarea
                  rows={2}
                  placeholder="Skills that need additional practice"
                  value={additionalPracticeSkills}
                  onChange={(e) => setAdditionalPracticeSkills(e.target.value)}
                  className="w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                />
                <textarea
                  rows={2}
                  placeholder="Recommendations for the next lesson"
                  value={nextLessonRecommendations}
                  onChange={(e) => setNextLessonRecommendations(e.target.value)}
                  className="sm:col-span-2 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                />
              </div>
            </div>

            {/* Overall Assessment */}
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Overall Assessment
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-ink-muted">Overall rating (1–5)</label>
                  <div className="mt-1 flex gap-1.5">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button
                        key={n}
                        type="button"
                        onClick={() => setOverallRating(overallRating === n ? null : n)}
                        className={`h-9 w-9 rounded-[10px] text-xs font-semibold transition-colors ${
                          overallRating === n ? "bg-primary text-white" : "bg-card border border-line text-ink hover:bg-cream-dark"
                        }`}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-muted">Current learning progress</label>
                  <select
                    value={learningProgress}
                    onChange={(e) => setLearningProgress(e.target.value)}
                    className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                  >
                    <option value="Needs foundation work">Needs foundation work</option>
                    <option value="Developing steadily">Developing steadily</option>
                    <option value="On track">On track</option>
                    <option value="Test ready">Test ready</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-muted">Final remarks</label>
                  <input
                    placeholder="Final remarks for the learner"
                    value={instructorRemarks}
                    onChange={(e) => setInstructorRemarks(e.target.value)}
                    className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm text-ink"
                  />
                </div>
              </div>
            </div>

            <ErrorBox error={error} />

            <div className="flex flex-wrap justify-end gap-2 pt-2">
              <button
                type="button"
                disabled={reportBusy}
                onClick={() => saveReport("draft")}
                className="rounded-[12px] border border-line bg-card px-4 py-2 text-xs font-semibold text-ink hover:bg-cream-dark disabled:opacity-50"
              >
                Save Draft
              </button>
              <button
                type="button"
                disabled={reportBusy}
                onClick={() => saveReport("submitted")}
                className="rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
              >
                {reportBusy ? "Saving…" : "Submit Report"}
              </button>
            </div>
          </div>
        )}

        {/* Saved & Submitted Reports List */}
        {reports.length === 0 ? (
          <div className="rounded-[14px] border border-dashed border-line p-5 text-center text-xs text-ink-muted">
            No learner reports created for this learner yet.
          </div>
        ) : (
          <div className="space-y-3">
            {reports.map((r) => (
              <div key={r.id} className="rounded-[14px] border border-line bg-cream/30 p-4 text-sm space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">
                      {r.lesson_date ? r.lesson_date : istDate(r.created_at)}
                    </span>
                    {r.lesson_type && (
                      <span className="rounded-full bg-cream px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
                        {LESSON_TYPE_LABEL[r.lesson_type as keyof typeof LESSON_TYPE_LABEL] ?? r.lesson_type}
                      </span>
                    )}
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        r.report_status === "submitted" ? "bg-mint text-ink" : "bg-butter text-ink"
                      }`}
                    >
                      {r.report_status === "submitted" ? "Submitted" : "Draft"}
                    </span>
                    {r.overall_rating != null && (
                      <span className="rounded-full bg-sky px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                        Overall: {r.overall_rating}/5
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-ink-muted">
                      {r.submitted_at
                        ? `Submitted ${istDate(r.submitted_at)}`
                        : `Saved ${istDate(r.updated_at)}`} · {r.instructor_name}
                    </span>
                    <button
                      type="button"
                      onClick={() => setViewingReport(viewingReport?.id === r.id ? null : r)}
                      className="rounded-[8px] border border-line bg-card px-2.5 py-1 text-xs font-medium text-ink hover:bg-cream-dark"
                    >
                      {viewingReport?.id === r.id ? "Hide" : "View"}
                    </button>
                    {r.report_status === "draft" && (
                      <button
                        type="button"
                        onClick={() => openEditDraft(r)}
                        className="rounded-[8px] bg-primary px-2.5 py-1 text-xs font-semibold text-white hover:bg-primary-hover"
                      >
                        Edit Draft
                      </button>
                    )}
                  </div>
                </div>

                {viewingReport?.id === r.id && (
                  <div className="mt-2 space-y-2 border-t border-line pt-3 text-xs text-ink">
                    {Object.keys(r.skill_assessments ?? {}).length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {REPORT_SKILLS.map((sk) => {
                          const val = r.skill_assessments[sk.key];
                          if (!val) return null;
                          const label = REPORT_SKILL_LEVELS.find((l) => l.value === val)?.label ?? val;
                          return (
                            <span key={sk.key} className="rounded-full border border-line bg-card px-2.5 py-0.5">
                              {sk.label}: <strong>{label}</strong>
                            </span>
                          );
                        })}
                      </div>
                    )}
                    {r.learning_progress && (
                      <div>
                        <strong>Progress:</strong> {r.learning_progress}
                      </div>
                    )}
                    {r.strengths && (
                      <div>
                        <strong>Performed well:</strong> {r.strengths}
                      </div>
                    )}
                    {r.improvement_areas && (
                      <div>
                        <strong>Needs improvement:</strong> {r.improvement_areas}
                      </div>
                    )}
                    {r.observed_difficulties && (
                      <div>
                        <strong>Observed difficulties:</strong> {r.observed_difficulties}
                      </div>
                    )}
                    {r.additional_practice_skills && (
                      <div>
                        <strong>Additional practice:</strong> {r.additional_practice_skills}
                      </div>
                    )}
                    {r.next_lesson_recommendations && (
                      <div>
                        <strong>Next lesson recommendations:</strong> {r.next_lesson_recommendations}
                      </div>
                    )}
                    {r.instructor_remarks && (
                      <div>
                        <strong>Remarks:</strong> {r.instructor_remarks}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
