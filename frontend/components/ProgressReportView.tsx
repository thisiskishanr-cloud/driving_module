"use client";

import { istDate } from "@/lib/time";
import { SKILL_LABEL, SKILLS, type ProgressSummary, type Readiness, type Skill, type SkillRating } from "@/lib/types";

export function ProgressReportView({ s }: { s: ProgressSummary }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
      <div className="space-y-5">
        <div className="rounded-[20px] border border-line bg-card p-5">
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
                <rect
                  x={x(1)}
                  y={y}
                  width={Math.max(4, x(r.mean) - x(1))}
                  height={barH}
                  rx={6}
                  fill={r.meets_minimum ? "#0E6B5C" : "#F2A81D"}
                />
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
      <div className="rounded-[20px] border border-line bg-card p-5 text-sm text-ink-muted">
        No instructor ratings yet.
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded-[20px] border border-line bg-card">
      <table className="w-full text-sm">
        <thead className="bg-cream/60 text-left text-xs font-medium text-ink-muted">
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
    <div className="space-y-4 rounded-[20px] border border-line bg-card p-5 text-sm">
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-xs font-medium text-ink-muted">Readiness score</div>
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
      <details className="rounded-[14px] bg-cream p-3 text-xs">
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
        <div className="text-xs font-medium text-ink-muted">Practice tests</div>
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
