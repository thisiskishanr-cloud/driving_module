"use client";

import { useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { ProgressReportView } from "@/components/ProgressReportView";
import { api } from "@/lib/api";
import type { ProgressSummary } from "@/lib/types";

export default function ParentProgressPage() {
  const [summary, setSummary] = useState<ProgressSummary | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api<ProgressSummary>("/progress/me").then(setSummary).catch(setError);
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          {summary ? `${summary.learner_name} — Progress report` : "Student progress report"}
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Skill ratings, test readiness, and practice test scores.
        </p>
      </div>

      <ErrorBox error={error} />

      {summary ? (
        <ProgressReportView s={summary} />
      ) : !error ? (
        <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
          Loading progress report…
        </div>
      ) : null}
    </div>
  );
}
