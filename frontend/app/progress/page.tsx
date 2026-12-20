"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { ProgressReportView } from "@/components/ProgressReportView";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { istDate, istTime, istToday } from "@/lib/time";
import {
  LESSON_TYPE_LABEL,
  SKILL_LABEL,
  SKILLS,
  type Learner,
  type Lesson,
  type Page,
  type PracticeAttempt,
  type ProgressSummary,
  type RateableLesson,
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
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Learner progress
          </h1>
        </div>
        <select
          aria-label="Select learner"
          value={learnerId}
          onChange={(e) => setLearnerId(e.target.value)}
          className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink focus:border-primary focus:outline-none"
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
        <ProgressReportView s={summary} />
      ) : (
        <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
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
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          My progress
        </h1>
      </div>
      <ErrorBox error={error} />
      {summary && <ProgressReportView s={summary} />}
      <PracticeTest onFinished={load} />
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
    <div className="space-y-4 rounded-[20px] border border-line bg-card p-5 text-sm">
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
// Instructor: rate own completed lessons
// =========================================================================================
function InstructorRatings() {
  const [tab, setTab] = useState<"reports" | "learner_progress">("reports");
  const [lessons, setLessons] = useState<RateableLesson[]>([]);
  const [assignedLearners, setAssignedLearners] = useState<{ id: string; name: string }[]>([]);
  const [reviewLearnerId, setReviewLearnerId] = useState("");
  const [reviewSummary, setReviewSummary] = useState<ProgressSummary | null>(null);
  const [ratingsByLesson, setRatingsByLesson] = useState<Record<string, SkillRating>>({});
  const [learnerFilter, setLearnerFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "pending" | "rated">("all");
  const [selected, setSelected] = useState<RateableLesson | null>(null);
  const [editing, setEditing] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadLearnerId, setUploadLearnerId] = useState("");
  const [uploadLessonId, setUploadLessonId] = useState("");
  const [scores, setScores] = useState<Partial<Record<Skill, number>>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [ls, rs, allLessons] = await Promise.all([
        api<RateableLesson[]>("/progress/rateable-lessons"),
        api<SkillRating[]>("/progress/ratings"),
        api<Lesson[]>("/lessons"),
      ]);
      setLessons(ls);
      setRatingsByLesson(Object.fromEntries(rs.map((r) => [r.lesson_id, r])));
      const learnerMap = new Map<string, string>();
      for (const l of allLessons) {
        if (l.status !== "cancelled") learnerMap.set(l.learner.id, l.learner.name);
      }
      const list = [...learnerMap.entries()]
        .map(([id, name]) => ({ id, name }))
        .sort((a, b) => a.name.localeCompare(b.name));
      setAssignedLearners(list);
      setReviewLearnerId((cur) => cur || list[0]?.id || "");
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (tab !== "learner_progress" || !reviewLearnerId) return;
    setReviewSummary(null);
    api<ProgressSummary>(`/progress/learners/${reviewLearnerId}`).then(setReviewSummary).catch(setError);
  }, [tab, reviewLearnerId]);

  const learnerOptions = useMemo(() => {
    const map = new Map<string, string>();
    for (const l of lessons) map.set(l.learner_id, l.learner_name);
    return [...map.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [lessons]);

  const filtered = useMemo(() => {
    return lessons.filter((l) => {
      if (learnerFilter && l.learner_id !== learnerFilter) return false;
      if (dateFilter && l.starts_at_local.slice(0, 10) !== dateFilter) return false;
      if (statusFilter === "pending" && l.rated) return false;
      if (statusFilter === "rated" && !l.rated) return false;
      return true;
    });
  }, [lessons, learnerFilter, dateFilter, statusFilter]);

  async function save() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const alreadyRated = Boolean(ratingsByLesson[selected.lesson_id]);
      await api(alreadyRated ? `/progress/ratings/${selected.lesson_id}` : "/progress/ratings", {
        method: alreadyRated ? "PUT" : "POST",
        body: { lesson_id: selected.lesson_id, ...scores, comment: comment || null },
      });
      setSelected(null);
      setEditing(false);
      setUploadOpen(false);
      setScores({});
      setComment("");
      await load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  function openUpload() {
    const nextOpen = !uploadOpen;
    setUploadOpen(nextOpen);
    if (nextOpen) {
      const firstLearner = learnerFilter || learnerOptions[0]?.[0] || "";
      setUploadLearnerId(firstLearner);
      const firstLesson = lessons.find((l) => l.learner_id === firstLearner && !l.rated)
        ?? lessons.find((l) => l.learner_id === firstLearner)
        ?? null;
      setUploadLessonId(firstLesson?.lesson_id ?? "");
      setSelected(firstLesson);
      setEditing(true);
      const existing = firstLesson ? ratingsByLesson[firstLesson.lesson_id] : undefined;
      if (existing) {
        const pre: Partial<Record<Skill, number>> = {};
        for (const k of SKILLS) if (existing[k] != null) pre[k] = existing[k]!;
        setScores(pre);
        setComment(existing.comment ?? "");
      } else {
        setScores({});
        setComment("");
      }
      setError(null);
    }
  }

  const uploadLearnerLessons = useMemo(
    () => lessons.filter((l) => l.learner_id === uploadLearnerId),
    [lessons, uploadLearnerId],
  );

  const skills = selected ? SKILLS.filter((k) => !(selected.vehicle_type === "two_wheeler" && k === "clutch")) : [];
  const existingReport = selected ? ratingsByLesson[selected.lesson_id] ?? null : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Class progress reports
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {tab === "reports"
              ? "Add or review datewise progress reports for any previous session you taught."
              : "Review full progress and ratings from previous instructors for learners assigned to you."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-[12px] border border-line bg-card p-1">
            <button
              type="button"
              onClick={() => setTab("reports")}
              className={`rounded-[8px] px-3 py-1 text-xs font-medium transition-colors ${
                tab === "reports" ? "bg-onyx text-white" : "text-ink-muted hover:text-ink"
              }`}
            >
              Class reports
            </button>
            <button
              type="button"
              onClick={() => setTab("learner_progress")}
              className={`rounded-[8px] px-3 py-1 text-xs font-medium transition-colors ${
                tab === "learner_progress" ? "bg-onyx text-white" : "text-ink-muted hover:text-ink"
              }`}
            >
              Learner progress
            </button>
          </div>

          {tab === "learner_progress" ? (
            <select
              aria-label="Select assigned learner"
              value={reviewLearnerId}
              onChange={(e) => setReviewLearnerId(e.target.value)}
              className="rounded-[12px] border border-line bg-card px-3 py-2 text-xs font-medium text-ink focus:border-primary focus:outline-none"
            >
              {assignedLearners.length === 0 && <option value="">No assigned learners</option>}
              {assignedLearners.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          ) : (
            <>
          <select
            aria-label="Filter by learner"
            value={learnerFilter}
            onChange={(e) => setLearnerFilter(e.target.value)}
            className="rounded-[12px] border border-line bg-card px-3 py-2 text-xs font-medium text-ink focus:border-primary focus:outline-none"
          >
            <option value="">All learners</option>
            {learnerOptions.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1 rounded-[12px] border border-line bg-card px-2.5 py-1.5">
            <input
              aria-label="Filter by date"
              type="date"
              max={istToday()}
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="bg-transparent text-xs font-medium text-ink focus:outline-none"
            />
            {dateFilter && (
              <button
                type="button"
                onClick={() => setDateFilter("")}
                className="rounded-[6px] px-1.5 py-0.5 text-[11px] font-medium text-ink-muted hover:bg-mist hover:text-ink"
              >
                Clear
              </button>
            )}
          </div>

          <div className="flex items-center gap-1 rounded-[12px] border border-line bg-card p-1">
            {(
              [
                ["all", "All"],
                ["pending", "Needs report"],
                ["rated", "Reported"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setStatusFilter(k)}
                className={`rounded-[8px] px-2.5 py-1 text-xs font-medium transition-colors ${
                  statusFilter === k ? "bg-primary text-white" : "text-ink-muted hover:text-ink"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={openUpload}
            className="rounded-[12px] bg-primary px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover"
          >
            {uploadOpen ? "Close upload" : "+ Upload class report"}
          </button>
            </>
          )}
        </div>
      </div>

      {tab === "learner_progress" ? (
        <>
          <ErrorBox error={error} />
          {assignedLearners.length === 0 ? (
            <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
              No learners are currently assigned to you.
            </div>
          ) : reviewSummary ? (
            <ProgressReportView s={reviewSummary} />
          ) : (
            <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
              Loading learner progress…
            </div>
          )}
        </>
      ) : (
        <>

      {uploadOpen && (
        <div className="rounded-[20px] border border-line bg-card p-5 text-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-ink">Upload class report</h2>
              <p className="text-xs text-ink-muted">Choose a learner and class date, then submit ratings below.</p>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Learner</span>
              <select
                value={uploadLearnerId}
                onChange={(e) => {
                  const lid = e.target.value;
                  setUploadLearnerId(lid);
                  const match = lessons.find((l) => l.learner_id === lid && !l.rated)
                    ?? lessons.find((l) => l.learner_id === lid)
                    ?? null;
                  setUploadLessonId(match?.lesson_id ?? "");
                  setSelected(match);
                  setEditing(true);
                  const ex = match ? ratingsByLesson[match.lesson_id] : undefined;
                  if (ex) {
                    const pre: Partial<Record<Skill, number>> = {};
                    for (const k of SKILLS) if (ex[k] != null) pre[k] = ex[k]!;
                    setScores(pre);
                    setComment(ex.comment ?? "");
                  } else {
                    setScores({});
                    setComment("");
                  }
                }}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                {learnerOptions.length === 0 && <option value="">No taught learners yet</option>}
                {learnerOptions.map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-medium text-ink-muted">Class date &amp; time</span>
              <select
                value={uploadLessonId}
                onChange={(e) => {
                  const id = e.target.value;
                  setUploadLessonId(id);
                  const match = lessons.find((l) => l.lesson_id === id) ?? null;
                  setSelected(match);
                  setEditing(true);
                  const ex = match ? ratingsByLesson[match.lesson_id] : undefined;
                  if (ex) {
                    const pre: Partial<Record<Skill, number>> = {};
                    for (const k of SKILLS) if (ex[k] != null) pre[k] = ex[k]!;
                    setScores(pre);
                    setComment(ex.comment ?? "");
                  } else {
                    setScores({});
                    setComment("");
                  }
                }}
                className="mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink focus:border-primary focus:bg-card focus:outline-none"
              >
                {uploadLearnerLessons.length === 0 && <option value="">No completed classes for this learner</option>}
                {uploadLearnerLessons.map((l) => (
                  <option key={l.lesson_id} value={l.lesson_id}>
                    {istDate(l.starts_at)} {istTime(l.starts_at)} · {LESSON_TYPE_LABEL[l.lesson_type]} ({l.rated ? "Reported" : "Needs report"})
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <ul className="divide-y divide-line rounded-[20px] border border-line bg-card text-sm self-start">
          {filtered.length === 0 && (
            <li className="p-6 text-center text-ink-muted">
              {lessons.length === 0 ? "No completed lessons yet." : "No completed lessons match these filters."}
            </li>
          )}
          {filtered.map((l) => {
            const isSel = selected?.lesson_id === l.lesson_id;
            return (
              <li
                key={l.lesson_id}
                className={`flex flex-wrap items-center gap-3 px-4 py-3 ${isSel ? "bg-mist/60" : ""}`}
              >
                <span className="w-44 whitespace-nowrap text-xs text-ink-muted">
                  {istDate(l.starts_at)} {istTime(l.starts_at)}
                </span>
                <span className="flex-1 font-semibold text-ink">{l.learner_name}</span>
                <span className="rounded-full bg-cream px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
                  {LESSON_TYPE_LABEL[l.lesson_type]}
                </span>
                {l.rated ? (
                  <button
                    type="button"
                    onClick={() => {
                      setSelected(l);
                      setEditing(false);
                      setError(null);
                    }}
                    className="rounded-full bg-mint px-2.5 py-0.5 text-xs font-semibold text-[#166534] hover:opacity-85"
                  >
                    View report
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setSelected(l);
                      setEditing(true);
                      setScores({});
                      setComment("");
                      setError(null);
                    }}
                    className="rounded-[12px] bg-primary px-3 py-1 text-xs font-semibold text-white hover:bg-primary-hover"
                  >
                    Add report
                  </button>
                )}
              </li>
            );
          })}
        </ul>

        {selected && (
          <div className="space-y-3 rounded-[20px] border border-line bg-card p-5 text-sm self-start">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-xs font-medium text-ink-muted">
                  {existingReport ? "Submitted progress report" : "Add progress report"}
                </div>
                <div className="mt-0.5 font-semibold text-ink">
                  {selected.learner_name} · {istDate(selected.starts_at)} {istTime(selected.starts_at)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close report panel"
                className="rounded-[8px] px-2 py-1 text-xs text-ink-muted hover:bg-mist hover:text-ink"
              >
                ✕
              </button>
            </div>

            {existingReport && !editing ? (
              <div className="space-y-2.5 border-t border-line pt-3">
                {skills.map((k) => (
                  <div key={k} className="flex items-center justify-between text-xs">
                    <span className="text-ink-muted">{SKILL_LABEL[k]}</span>
                    <span className="font-semibold tabular-nums text-ink">
                      {existingReport[k] != null ? `${existingReport[k]} / 5` : "—"}
                    </span>
                  </div>
                ))}
                {existingReport.comment && (
                  <p className="rounded-[12px] bg-mist p-3 text-xs text-ink">{existingReport.comment}</p>
                )}
                <button
                  type="button"
                  onClick={() => {
                    const pre: Partial<Record<Skill, number>> = {};
                    for (const k of SKILLS) if (existingReport[k] != null) pre[k] = existingReport[k]!;
                    setScores(pre);
                    setComment(existingReport.comment ?? "");
                    setEditing(true);
                  }}
                  className="mt-2 w-full rounded-[12px] border border-line bg-card py-2 text-xs font-semibold text-ink hover:bg-mist"
                >
                  Edit / Re-upload report
                </button>
              </div>
            ) : (
              <>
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
                  placeholder="Session notes for the learner (optional)"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  className="w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none"
                />
                <ErrorBox error={error} />
                <button
                  type="button"
                  disabled={busy}
                  onClick={save}
                  className="w-full rounded-[12px] bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
                >
                  {busy ? "Saving…" : "Save report"}
                </button>
              </>
            )}
          </div>
        )}
      </div>
        </>
      )}
    </div>
  );
}
