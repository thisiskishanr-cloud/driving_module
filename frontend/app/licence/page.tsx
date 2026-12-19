"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { istDate, istTime, istToday } from "@/lib/time";
import type { BoardColumn, Enrollment, ExpiryBadge, LicenceCase, TestAttempt } from "@/lib/types";
import { SKILL_LABEL, type Skill } from "@/lib/types";

const COLUMNS: { key: BoardColumn; label: string; hint: string; headerBg: string }[] = [
  { key: "ll_applied", label: "LL applied", hint: "Waiting for RTO to issue LL", headerBg: "bg-sky" },
  { key: "waiting_30_days", label: "Waiting 30 days", hint: "Test allowed from issue + 30d", headerBg: "bg-butter" },
  { key: "test_booked", label: "Test booked", hint: "Practised vehicle reserved", headerBg: "bg-lavender" },
  { key: "passed", label: "Passed", hint: "Verified by 2nd staff member", headerBg: "bg-mint" },
  { key: "failed", label: "Failed", hint: "Extra lessons, then retest", headerBg: "bg-rose" },
];

const BADGE_STYLE: Record<ExpiryBadge["level"], string> = {
  ok: "bg-cream text-ink-muted",
  warning: "bg-butter text-ink",
  critical: "bg-rose text-ink",
  expired: "bg-rose text-ink ring-1 ring-ink/25",
};

const fmtDate = (ymd: string | null) =>
  ymd ? new Date(`${ymd}T12:00:00+05:30`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—";

function ExpiryPill({ badge }: { badge: ExpiryBadge | null }) {
  if (!badge) return null;
  const text =
    badge.days_left < 0 ? `LL expired ${-badge.days_left}d ago` : badge.days_left === 0 ? "LL expires today" : `LL expires in ${badge.days_left}d`;
  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${BADGE_STYLE[badge.level]}`} title={`Expiry ${fmtDate(badge.ll_expiry_date)}`}>
      {text}
    </span>
  );
}

function openAttempt(c: LicenceCase): TestAttempt | undefined {
  return c.attempts.find((a) => a.result === "pending" && !a.cancelled_at);
}

function lastAttempt(c: LicenceCase): TestAttempt | undefined {
  return [...c.attempts].reverse().find((a) => !a.cancelled_at);
}

export default function LicencePage() {
  const { me } = useAuth();
  if (!me) return null;
  if (me.role === "learner") return <MyLicence />;
  if (me.role === "instructor" || me.role === "owner") {
    return (
      <div className="rounded-[20px] bg-card p-6 text-sm text-ink-muted shadow-soft">
        {me.role === "owner"
          ? "Individual licence tracking is not shown in the Owner view."
          : "The licence pipeline is run by the office."}
      </div>
    );
  }
  return <Board />;
}

// =========================================================================================
// Office / owner: Kanban
// =========================================================================================
function Board() {
  const [cases, setCases] = useState<LicenceCase[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [jobResult, setJobResult] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);

  const load = useCallback(async () => {
    try {
      setCases(await api<LicenceCase[]>("/licence/board"));
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function runAlerts() {
    setJobResult(null);
    try {
      const r = await api<{ alerts_sent: number; already_sent: number; cases_checked: number }>("/licence/jobs/expiry-alerts", {
        method: "POST",
      });
      setJobResult(`Checked ${r.cases_checked} cases: ${r.alerts_sent} alert(s) sent, ${r.already_sent} already sent earlier.`);
    } catch (e) {
      setError(e);
    }
  }

  const current = cases.find((c) => c.id === selected) ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">RTO workflow</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            Licence pipeline
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Test window = LL issue + 30 days … LL expiry (issue + 6 months), computed by the server.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowNew((v) => !v)}
            className="rounded-[12px] bg-primary px-4 py-2 text-sm font-semibold text-white shadow-soft transition-colors hover:bg-primary-hover"
          >
            {showNew ? "Close" : "+ Open a case"}
          </button>
          <button
            type="button"
            onClick={runAlerts}
            className="rounded-[12px] border border-line bg-card px-4 py-2 text-sm font-medium text-ink shadow-soft hover:bg-cream-dark"
            title="Idempotent: re-running never double-sends"
          >
            Run expiry alerts
          </button>
        </div>
      </div>

      {jobResult && (
        <div className="rounded-[20px] bg-mint px-4 py-3 text-sm font-medium text-ink shadow-soft">
          {jobResult}
        </div>
      )}
      <ErrorBox error={error} />
      {showNew && (
        <NewCase
          onCreated={() => {
            setShowNew(false);
            load();
          }}
          existing={new Set(cases.map((c) => c.enrollment_id))}
        />
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
          {COLUMNS.map((col) => {
            const items = cases.filter((c) => c.column === col.key);
            return (
              <section key={col.key} className="flex flex-col rounded-[20px] bg-cream-dark/55 p-2.5">
                <header className={`mb-2.5 rounded-[14px] px-3 py-2.5 ${col.headerBg}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-ink">{col.label}</span>
                    <span className="rounded-full bg-card/80 px-2 py-0.5 text-xs font-semibold text-ink">{items.length}</span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-ink-muted">{col.hint}</div>
                </header>
                <div className="space-y-2.5">
                  {items.map((c) => (
                    <Card key={c.id} c={c} active={c.id === selected} onClick={() => setSelected(c.id)} />
                  ))}
                  {items.length === 0 && (
                    <div className="rounded-[16px] border border-dashed border-line px-2 py-4 text-center text-xs text-ink-muted">
                      No cases
                    </div>
                  )}
                </div>
              </section>
            );
          })}
        </div>
        <aside>
          {current ? (
            <CasePanel c={current} onChanged={load} onClose={() => setSelected(null)} />
          ) : (
            <div className="rounded-[20px] border border-dashed border-line bg-card/60 p-5 text-sm text-ink-muted">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Case details</div>
              <p className="mt-1.5">
                Select a card to issue the LL, book the RTO test, record a result, or verify a pass.
              </p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

function Card({ c, active, onClick }: { c: LicenceCase; active: boolean; onClick: () => void }) {
  const open = openAttempt(c);
  const last = lastAttempt(c);
  return (
    <button
      type="button"
      onClick={onClick}
      className={`w-full space-y-2 rounded-[16px] bg-card p-3.5 text-left text-xs shadow-soft transition-shadow ${
        active ? "ring-2 ring-accent" : "hover:shadow-md"
      }`}
    >
      <div className="flex items-start justify-between gap-1.5">
        <span className="text-sm font-semibold text-ink">{c.learner_name}</span>
        {c.readiness && (
          <span
            className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
              c.readiness.ready_for_test ? "bg-mint text-ink" : "bg-cream text-ink-muted"
            }`}
            title="Readiness score (instructor ratings 70%, practice tests 30%)"
          >
            {c.readiness.score}
            {c.readiness.ready_for_test ? " · ready" : ""}
          </span>
        )}
      </div>
      <div className="text-ink-muted">{c.course_name}</div>
      <div className="flex flex-wrap gap-1.5">
        <ExpiryPill badge={c.expiry_badge} />
        {c.status === "ll_issued" &&
          (c.test_window_open ? (
            <span className="rounded-full bg-mint px-2 py-0.5 text-[11px] font-semibold text-ink">Eligible now</span>
          ) : (
            <span className="rounded-full bg-sky px-2 py-0.5 text-[11px] font-semibold text-ink">
              Test from {fmtDate(c.earliest_test_date)}
            </span>
          ))}
        {c.status === "awaiting_verification" && (
          <span className="rounded-full bg-lavender px-2 py-0.5 text-[11px] font-semibold text-ink">Pass · verify</span>
        )}
        {open?.learner_reported_result && (
          <span className="rounded-full bg-butter px-2 py-0.5 text-[11px] font-semibold text-ink">
            Learner says {open.learner_reported_result}
          </span>
        )}
      </div>
      {open && (
        <div className="text-ink-muted">
          Test {istDate(open.starts_at)} {istTime(open.starts_at)} · {open.vehicle_registration}
        </div>
      )}
      {c.status === "failed" && (
        <div className="font-medium text-ink">
          {last?.result === "absent" ? "Missed test" : "Failed"} · retest from {fmtDate(c.retest_not_before)}
        </div>
      )}
      {c.status === "passed" && <div className="font-semibold text-primary">DL {c.dl_number}</div>}
    </button>
  );
}

function useAction(onChanged: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function run(path: string, body: object) {
    setBusy(true);
    setError(null);
    try {
      await api(path, { method: "POST", body });
      onChanged();
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

const inputCls =
  "mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none";
const primaryBtn =
  "rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50";

function CasePanel({ c, onChanged, onClose }: { c: LicenceCase; onChanged: () => void; onClose: () => void }) {
  const { busy, error, run } = useAction(onChanged);
  const open = openAttempt(c);
  const [llNumber, setLlNumber] = useState("");
  const [issueDate, setIssueDate] = useState(istToday());
  const [testDay, setTestDay] = useState(c.retest_not_before && c.retest_not_before > istToday() ? c.retest_not_before : istToday(1));
  const [testTime, setTestTime] = useState("10:00");
  const [result, setResult] = useState<"pass" | "fail" | "absent">("pass");
  const [docRef, setDocRef] = useState("");
  const [notes, setNotes] = useState("");
  const [dl, setDl] = useState("");
  const awaiting = c.attempts.find((a) => a.result === "pass" && !a.verified_at);

  return (
    <div className="space-y-4 rounded-[20px] bg-card p-5 text-sm shadow-soft">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Licence case</div>
          <div className="mt-0.5 text-lg font-semibold text-ink">{c.learner_name}</div>
          <div className="text-xs text-ink-muted">
            {c.course_name} · {c.vehicle_class.replace("_", "-")}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-full p-1.5 text-ink-muted hover:bg-cream hover:text-ink"
          aria-label="Close case details"
        >
          ✕
        </button>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-xs">
        <dt className="font-medium text-ink-muted">Applied</dt>
        <dd className="text-ink">
          {fmtDate(c.applied_on)} {c.application_number && <span className="text-ink-muted">({c.application_number})</span>}
        </dd>
        <dt className="font-medium text-ink-muted">LL</dt>
        <dd className="text-ink">{c.ll_number ? `${c.ll_number}, issued ${fmtDate(c.ll_issue_date)}` : "Not issued yet"}</dd>
        <dt className="font-medium text-ink-muted">Test window</dt>
        <dd className="text-ink">
          {c.earliest_test_date ? `${fmtDate(c.earliest_test_date)} → ${fmtDate(c.ll_expiry_date)}` : "—"}{" "}
          <span className="text-ink-muted">(computed)</span>
        </dd>
        {c.retest_not_before && (
          <>
            <dt className="font-medium text-ink-muted">Retest from</dt>
            <dd className="text-ink">{fmtDate(c.retest_not_before)}</dd>
          </>
        )}
      </dl>
      <ExpiryPill badge={c.expiry_badge} />

      {c.readiness && (
        <div className="space-y-1.5 rounded-[14px] bg-cream p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-ink">Readiness {c.readiness.score}/100</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${c.readiness.ready_for_test ? "bg-mint text-ink" : "bg-butter text-ink"}`}>
              {c.readiness.ready_for_test ? "Ready for test" : "Not ready yet"}
            </span>
          </div>
          <ul className="space-y-0.5 text-ink">
            {c.readiness.gates.map((g) => (
              <li key={g.gate}>
                <span className={g.passed ? "text-primary font-bold" : "font-bold text-ink"}>{g.passed ? "✓" : "✗"}</span> {g.rule}
              </li>
            ))}
          </ul>
          <Link href={`/progress?learner=${c.learner_id}`} className="inline-block font-semibold text-primary underline">
            See every input →
          </Link>
        </div>
      )}

      {c.status === "ll_applied" && (
        <Section title="Record issued learner's licence">
          <input placeholder="LL number" value={llNumber} onChange={(e) => setLlNumber(e.target.value)} className={inputCls} />
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Issue date
            <input type="date" value={issueDate} max={istToday()} onChange={(e) => setIssueDate(e.target.value)} className={inputCls} />
          </label>
          <button
            type="button"
            disabled={busy}
            className={primaryBtn}
            onClick={() => run(`/licence/cases/${c.id}/issue-ll`, { ll_number: llNumber, ll_issue_date: issueDate })}
          >
            Issue LL
          </button>
        </Section>
      )}

      {(c.status === "ll_issued" || c.status === "failed") && (
        <Section title={c.status === "failed" ? "Book the retest" : "Book the RTO test"}>
          <div className="grid grid-cols-2 gap-2">
            <input type="date" value={testDay} onChange={(e) => setTestDay(e.target.value)} className={inputCls} />
            <input type="time" step={900} value={testTime} onChange={(e) => setTestTime(e.target.value)} className={inputCls} />
          </div>
          <p className="text-xs text-ink-muted">Reserves the learner&apos;s most-practised vehicle and an instructor for the test slot.</p>
          <button
            type="button"
            disabled={busy}
            className={primaryBtn}
            onClick={() => run(`/licence/cases/${c.id}/book-test`, { starts_at: `${testDay}T${testTime}:00+05:30` })}
          >
            Book test
          </button>
        </Section>
      )}

      {open && (
        <Section title={`Attempt ${open.attempt_no}: ${istDate(open.starts_at)} ${istTime(open.starts_at)} · ${open.vehicle_registration}`}>
          {open.learner_reported_result && (
            <p className="rounded-[12px] bg-butter px-3 py-2 text-xs text-ink">
              Learner reported “{open.learner_reported_result}”. Informational only: record the RTO result below.
            </p>
          )}
          <div className="flex gap-4 text-xs font-medium text-ink">
            {(["pass", "fail", "absent"] as const).map((r) => (
              <label key={r} className="flex items-center gap-1.5">
                <input type="radio" checked={result === r} onChange={() => setResult(r)} className="accent-primary" /> {r}
              </label>
            ))}
          </div>
          <input placeholder="RTO document reference" value={docRef} onChange={(e) => setDocRef(e.target.value)} className={inputCls} />
          <input placeholder="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} className={inputCls} />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              className={primaryBtn}
              onClick={() => run(`/licence/attempts/${open.id}/result`, { result, document_reference: docRef, notes: notes || null })}
            >
              Record result
            </button>
            <button
              type="button"
              disabled={busy}
              className="rounded-[12px] border border-line bg-cream px-3.5 py-2 text-xs font-medium text-ink hover:bg-cream-dark"
              onClick={() => run(`/licence/attempts/${open.id}/cancel`, { reason: "Rescheduled by the office" })}
            >
              Cancel test
            </button>
          </div>
        </Section>
      )}

      {awaiting && (
        <Section title="Verify the pass">
          <p className="text-xs text-ink-muted">
            Recorded with document {awaiting.document_reference}. A different staff member must verify it; until then it does not count.
          </p>
          <input placeholder="Driving licence number" value={dl} onChange={(e) => setDl(e.target.value)} className={inputCls} />
          <button
            type="button"
            disabled={busy}
            className={primaryBtn}
            onClick={() => run(`/licence/attempts/${awaiting.id}/verify`, { dl_number: dl })}
          >
            Verify pass
          </button>
        </Section>
      )}

      {c.suggestions.length > 0 && (
        <Section title="Extra-lesson suggestions">
          {c.suggestions.map((s) => (
            <div key={s.id} className="rounded-[12px] bg-rose p-3 text-xs text-ink">
              <b>{s.suggested_lessons} lessons</b> focusing on {s.focus_skills.map((k) => SKILL_LABEL[k as Skill] ?? k).join(", ")}.
              <div className="mt-0.5 text-ink-muted">{s.reason}</div>
            </div>
          ))}
          <Link href="/book" className="inline-block text-xs font-semibold text-primary underline">
            Book extra lessons →
          </Link>
        </Section>
      )}

      {c.attempts.length > 0 && (
        <Section title="Attempts">
          <ul className="space-y-1 text-xs text-ink">
            {c.attempts.map((a) => (
              <li key={a.id}>
                #{a.attempt_no} {fmtDate(a.test_date)} · {a.vehicle_registration} ·{" "}
                <b>{a.cancelled_at ? "cancelled" : a.result}</b>
                {a.result === "pass" && (a.counts_as_pass ? " (verified)" : " (awaiting verification)")}
                {a.document_reference && <span className="text-ink-muted"> · {a.document_reference}</span>}
              </li>
            ))}
          </ul>
        </Section>
      )}
      <ErrorBox error={error} />
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2.5 border-t border-line pt-3">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">{title}</div>
      {children}
    </div>
  );
}

function NewCase({ onCreated, existing }: { onCreated: () => void; existing: Set<string> }) {
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [enrollmentId, setEnrollmentId] = useState("");
  const [appliedOn, setAppliedOn] = useState(istToday());
  const [appNo, setAppNo] = useState("");
  const { busy, error, run } = useAction(onCreated);

  useEffect(() => {
    api<Enrollment[]>("/enrollments", { query: { status: "active" } }).then((rows) => {
      const open = rows.filter((e) => !existing.has(e.id) && !e.course.code?.startsWith("TRIAL_"));
      setEnrollments(open);
      setEnrollmentId(open[0]?.id ?? "");
    });
  }, [existing]);

  return (
    <div className="flex flex-wrap items-end gap-3 rounded-[20px] bg-card p-5 text-sm shadow-soft">
      <label className="block flex-1 min-w-[200px]">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Learner &amp; course</span>
        <select value={enrollmentId} onChange={(e) => setEnrollmentId(e.target.value)} className={inputCls}>
          {enrollments.length === 0 && <option value="">Every enrollment already has a case</option>}
          {enrollments.map((e) => (
            <option key={e.id} value={e.id}>
              {e.learner_name} — {e.course.name}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">LL applied on</span>
        <input type="date" value={appliedOn} max={istToday()} onChange={(e) => setAppliedOn(e.target.value)} className={inputCls} />
      </label>
      <label className="block">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Application no. (optional)</span>
        <input value={appNo} onChange={(e) => setAppNo(e.target.value)} className={inputCls} />
      </label>
      <button
        type="button"
        disabled={busy || !enrollmentId}
        className={primaryBtn}
        onClick={() => run("/licence/cases", { enrollment_id: enrollmentId, applied_on: appliedOn, application_number: appNo || null })}
      >
        Open case
      </button>
      <div className="w-full">
        <ErrorBox error={error} />
      </div>
    </div>
  );
}

// =========================================================================================
// Learner portal
// =========================================================================================
function MyLicence() {
  const [cases, setCases] = useState<LicenceCase[]>([]);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    api<LicenceCase[]>("/licence/me").then(setCases).catch(setError);
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const { busy, error: actError, run } = useAction(load);

  return (
    <div className="max-w-2xl space-y-5">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Learner portal</div>
        <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          My licence
        </h1>
      </div>
      <ErrorBox error={error} />
      {cases.length === 0 && (
        <div className="rounded-[20px] border border-dashed border-line bg-card/60 p-6 text-sm text-ink-muted">
          No licence case yet. The office opens one when you apply for your LL.
        </div>
      )}
      {cases.map((c) => {
        const last = lastAttempt(c);
        const reportable = last && last.result === "pending" && new Date(last.starts_at) < new Date();
        const col = COLUMNS.find((x) => x.key === c.column);
        return (
          <div key={c.id} className="space-y-3 rounded-[20px] bg-card p-5 text-sm shadow-soft">
            <div className="flex items-center justify-between gap-2">
              <span className="text-base font-semibold text-ink">{c.course_name}</span>
              <span className={`rounded-full px-3 py-0.5 text-xs font-semibold text-ink ${col?.headerBg ?? "bg-cream"}`}>
                {col?.label}
              </span>
            </div>
            <ExpiryPill badge={c.expiry_badge} />
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-xs">
              <dt className="font-medium text-ink-muted">LL</dt>
              <dd className="text-ink">{c.ll_number ?? "Applied, not issued yet"}</dd>
              <dt className="font-medium text-ink-muted">Test window</dt>
              <dd className="text-ink">{c.earliest_test_date ? `${fmtDate(c.earliest_test_date)} → ${fmtDate(c.ll_expiry_date)}` : "—"}</dd>
              {last && (
                <>
                  <dt className="font-medium text-ink-muted">Test</dt>
                  <dd className="text-ink">
                    {istDate(last.starts_at)} {istTime(last.starts_at)} · {last.vehicle_registration} · {last.result}
                    {last.result === "pass" && !last.counts_as_pass && " (awaiting office verification)"}
                  </dd>
                </>
              )}
              {c.dl_number && (
                <>
                  <dt className="font-medium text-ink-muted">Driving licence</dt>
                  <dd className="font-semibold text-primary">{c.dl_number}</dd>
                </>
              )}
            </dl>
            {reportable && (
              <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
                <span className="text-xs text-ink-muted">How did your test go? (office still records official result)</span>
                <button
                  type="button"
                  disabled={busy}
                  className="rounded-[12px] bg-mint px-3 py-1.5 text-xs font-semibold text-ink"
                  onClick={() => run(`/licence/cases/${c.id}/self-report`, { result: "pass" })}
                >
                  I passed
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="rounded-[12px] bg-rose px-3 py-1.5 text-xs font-semibold text-ink"
                  onClick={() => run(`/licence/cases/${c.id}/self-report`, { result: "fail" })}
                >
                  I didn&apos;t pass
                </button>
                {last?.learner_reported_result && <span className="text-xs text-ink-muted">You said: {last.learner_reported_result}</span>}
              </div>
            )}
            {c.suggestions.map((s) => (
              <div key={s.id} className="rounded-[14px] bg-rose p-3 text-xs text-ink">
                Suggested: {s.suggested_lessons} extra lessons ({s.focus_skills.map((k) => SKILL_LABEL[k as Skill] ?? k).join(", ")}). Retest from{" "}
                {fmtDate(s.retest_not_before)}.
              </div>
            ))}
          </div>
        );
      })}
      <ErrorBox error={actError} />
    </div>
  );
}
