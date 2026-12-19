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
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900">
      <div className="flex items-center gap-2">
        <code className="rounded bg-red-100 px-1.5 py-0.5 text-xs font-semibold">{body.code}</code>
        <span className="font-medium">{body.message}</span>
      </div>
      {reasons && (
        <ul className="mt-2 list-inside list-disc text-xs">
          {Object.entries(reasons).map(([who, code]) => (
            <li key={who}>
              {who}: <code>{code}</code>
            </li>
          ))}
        </ul>
      )}
      {rest.length > 0 && (
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 text-xs text-red-800">
          {rest.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="font-mono">{k}</dt>
              <dd className="font-mono break-all">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
