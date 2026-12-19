"use client";

import { ApiError } from "@/lib/api";

/** Renders an API error with its machine-readable code and structured details. */
export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const body =
    error instanceof ApiError
      ? error.body
      : { code: "CLIENT_ERROR", message: String((error as Error)?.message ?? error), details: {} };
  const details = body.details ?? {};
  const reasons = (details.reasons ?? null) as Record<string, string> | null;
  const rest = Object.entries(details).filter(([k]) => k !== "reasons");
  return (
    <div role="alert" className="rounded-[20px] border border-ink/10 bg-rose p-4 text-sm text-ink shadow-soft">
      <div className="flex flex-wrap items-center gap-2">
        <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" className="h-4 w-4 shrink-0 text-ink">
          <path
            fillRule="evenodd"
            d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z"
            clipRule="evenodd"
          />
        </svg>
        <code className="rounded-full bg-card/80 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-ink">
          {body.code}
        </code>
        <span className="font-medium">{body.message}</span>
      </div>
      {reasons && (
        <ul className="mt-2.5 list-inside list-disc space-y-0.5 text-xs text-ink/90">
          {Object.entries(reasons).map(([who, code]) => (
            <li key={who}>
              {who}: <code className="rounded bg-card/60 px-1 py-0.5">{code}</code>
            </li>
          ))}
        </ul>
      )}
      {rest.length > 0 && (
        <dl className="mt-2.5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs text-ink/90">
          {rest.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="font-mono font-semibold">{k}</dt>
              <dd className="font-mono break-all">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
