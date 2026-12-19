"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorBox } from "@/components/ErrorBox";
import { api } from "@/lib/api";
import { isStaff, useAuth } from "@/lib/auth";
import { istDate, istTime } from "@/lib/time";
import type { EnrollmentBill, PaymentMethod, PaymentResult, TestRelease } from "@/lib/types";

function fmtInr(paise: number): string {
  const neg = paise < 0;
  const abs = Math.abs(paise);
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  return `${neg ? "-" : ""}₹${whole.toLocaleString("en-IN")}.${String(frac).padStart(2, "0")}`;
}

export default function MoneyPage() {
  const { me } = useAuth();
  if (!me) return null;
  if (me.role === "owner") {
    return (
      <div className="rounded-[20px] bg-card p-6 text-sm text-ink-muted shadow-soft">
        Money management is not shown in the Owner view. Use the Dashboard for financial overview.
      </div>
    );
  }
  return <MoneyContent />;
}

function MoneyContent() {
  const { me } = useAuth();
  const [bills, setBills] = useState<EnrollmentBill[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api<EnrollmentBill[]>("/money/bills");
      setBills(data);
      setSelectedId((cur) => (cur && data.some((b) => b.enrollment_id === cur) ? cur : data[0]?.enrollment_id ?? ""));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!me) return null;
  if (me.role === "instructor") {
    return (
      <div className="rounded-[20px] bg-card p-6 text-sm text-ink-muted shadow-soft">
        Learner billing and payments are managed by the office.
      </div>
    );
  }

  const selected = bills.find((b) => b.enrollment_id === selectedId) ?? null;
  const staff = isStaff(me);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Billing &amp; ledger</div>
          <h1 className="mt-1 text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            {staff ? "Learner bills & payments" : "My fee statement"}
          </h1>
        </div>
        {bills.length > 0 && (
          <select
            aria-label="Select enrollment bill"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-sm text-ink shadow-soft focus:border-primary focus:outline-none"
          >
            {bills.map((b) => (
              <option key={b.enrollment_id} value={b.enrollment_id}>
                {b.learner_name} — {b.course_name} (Due {b.balance_due_display})
              </option>
            ))}
          </select>
        )}
      </div>

      <ErrorBox error={error} />

      {loading ? (
        <div className="rounded-[20px] bg-card p-8 text-center text-sm text-ink-muted shadow-soft">
          Loading bills…
        </div>
      ) : !selected ? (
        <div className="rounded-[20px] border border-dashed border-line bg-card/60 p-8 text-center text-sm text-ink-muted">
          No enrollments found.
        </div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
          <div className="space-y-5">
            <BillSummaryCards bill={selected} />
            <BillLinesCard bill={selected} />
            <LedgerCard bill={selected} staff={staff} onChanged={load} />
          </div>
          {staff && (
            <div className="space-y-5">
              <RecordPaymentCard bill={selected} onChanged={load} />
              <GovtFeeCard bill={selected} onChanged={load} />
              <TestReleaseCard bill={selected} isOwner={me.role === "owner"} onChanged={load} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function BillSummaryCards({ bill }: { bill: EnrollmentBill }) {
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <div className="rounded-[20px] bg-card p-5 shadow-soft">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Total bill</div>
        <div className="mt-1 text-[28px] font-semibold tabular-nums text-ink">{bill.bill_total_display}</div>
        <div className="mt-1 text-xs text-ink-muted">
          Incl. {fmtInr(bill.gst_total_paise)} GST · {fmtInr(bill.govt_fee_total_paise)} govt pass-through
        </div>
      </div>
      <div className="rounded-[20px] bg-card p-5 shadow-soft">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Net paid</div>
        <div className="mt-1 text-[28px] font-semibold tabular-nums text-primary">{bill.net_paid_display}</div>
        <div className="mt-1 text-xs text-ink-muted">
          {bill.refunded_total_paise > 0 ? `After ${fmtInr(bill.refunded_total_paise)} refunded` : "All receipts verified"}
        </div>
      </div>
      <div className="rounded-[20px] bg-card p-5 shadow-soft">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Balance due</div>
        <div className="mt-1 text-[28px] font-semibold tabular-nums text-ink">{bill.balance_due_display}</div>
        <div className="mt-1.5">
          <span
            className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-ink ${
              bill.balance_due_paise === 0 ? "bg-mint" : "bg-butter"
            }`}
          >
            {bill.balance_due_paise === 0 ? "Cleared" : "Part payment open"}
          </span>
        </div>
      </div>
    </div>
  );
}

function BillLinesCard({ bill }: { bill: EnrollmentBill }) {
  return (
    <div className="overflow-x-auto rounded-[20px] bg-card p-5 shadow-soft">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Derived from enrollment &amp; lessons</div>
          <h2 className="mt-0.5 text-base font-semibold text-ink">Itemized bill</h2>
        </div>
        <span className="rounded-full bg-cream px-3 py-0.5 text-xs font-medium text-ink-muted">{bill.course_name}</span>
      </div>
      <table className="w-full text-sm">
        <thead className="border-b border-line text-left text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          <tr>
            <th className="py-2 pr-3">Item</th>
            <th className="py-2 pr-3">Type</th>
            <th className="py-2 pr-3 text-right">Base</th>
            <th className="py-2 pr-3 text-right">CGST+SGST</th>
            <th className="py-2 text-right">Total</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {bill.lines.map((l, i) => (
            <tr key={`${l.kind}-${i}`}>
              <td className="py-2.5 pr-3 text-ink">{l.description}</td>
              <td className="py-2.5 pr-3">
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-ink ${
                    l.is_govt_fee
                      ? "bg-sky"
                      : l.kind === "extra_lesson" || l.kind === "refresher_lesson"
                        ? "bg-peach"
                        : "bg-mint"
                  }`}
                >
                  {l.is_govt_fee ? "Govt (0% GST)" : l.kind.replace("_", " ")}
                </span>
              </td>
              <td className="py-2.5 pr-3 text-right tabular-nums text-ink-muted">{fmtInr(l.base_paise)}</td>
              <td className="py-2.5 pr-3 text-right tabular-nums text-ink-muted">
                {l.is_govt_fee ? "₹0.00" : `${fmtInr(l.cgst_paise)} + ${fmtInr(l.sgst_paise)}`}
              </td>
              <td className="py-2.5 text-right font-semibold tabular-nums text-ink">{l.total_display}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LedgerCard({ bill, staff, onChanged }: { bill: EnrollmentBill; staff: boolean; onChanged: () => void }) {
  const [refundTarget, setRefundTarget] = useState<string | null>(null);
  const [refundRupees, setRefundRupees] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submitRefund(paymentId: string) {
    setBusy(true);
    setError(null);
    try {
      await api(`/money/payments/${paymentId}/refund`, {
        method: "POST",
        body: {
          amount_paise: Math.round(Number(refundRupees) * 100),
          reason,
          idempotency_key: `ref-${paymentId}-${Date.now()}`,
        },
      });
      setRefundTarget(null);
      setRefundRupees("");
      setReason("");
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 rounded-[20px] bg-card p-5 shadow-soft">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Append-only</div>
          <h2 className="mt-0.5 text-base font-semibold text-ink">Payment &amp; refund ledger</h2>
        </div>
        {staff && bill.max_prorated_refund_paise > 0 && (
          <span className="rounded-full bg-cream px-3 py-0.5 text-xs text-ink-muted">
            Pro-rated refund cap: {fmtInr(bill.max_prorated_refund_paise)}
          </span>
        )}
      </div>

      <ErrorBox error={error} />

      {bill.ledger.length === 0 ? (
        <div className="rounded-[14px] bg-cream/60 p-4 text-xs text-ink-muted">No payments recorded yet.</div>
      ) : (
        <ul className="space-y-2.5">
          {bill.ledger.map((e) => (
            <li key={e.id} className="rounded-[16px] bg-cream/60 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-ink ${
                      e.entry_type === "payment" ? "bg-mint" : "bg-rose"
                    }`}
                  >
                    {e.entry_type}
                  </span>
                  <span className="font-semibold uppercase text-ink">{e.method}</span>
                  <span className="text-ink-muted">
                    {istDate(e.recorded_at)} {istTime(e.recorded_at)}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold tabular-nums text-ink">
                    {e.entry_type === "refund" ? "-" : ""}
                    {e.amount_display}
                  </span>
                  {staff && e.entry_type === "payment" && (
                    <button
                      type="button"
                      onClick={() => {
                        setRefundTarget(refundTarget === e.id ? null : e.id);
                        setRefundRupees(String(Math.min(e.amount_paise, bill.max_prorated_refund_paise) / 100));
                      }}
                      className="rounded-[10px] border border-line bg-card px-2.5 py-1 text-[11px] font-semibold text-ink hover:bg-cream-dark"
                    >
                      Refund
                    </button>
                  )}
                </div>
              </div>
              {e.refund_reason && <div className="mt-1 text-ink-muted">Reason: {e.refund_reason}</div>}
              <div className="mt-1 font-mono text-[10px] text-ink-muted">key: {e.idempotency_key}</div>

              {refundTarget === e.id && (
                <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-line pt-3">
                  <label className="block">
                    <span className="text-[10px] font-semibold uppercase text-ink-muted">Amount (₹)</span>
                    <input
                      type="number"
                      step="0.01"
                      min="1"
                      value={refundRupees}
                      onChange={(ev) => setRefundRupees(ev.target.value)}
                      className="mt-1 w-28 rounded-[10px] border border-line bg-card px-2.5 py-1.5 text-xs"
                    />
                  </label>
                  <label className="block flex-1 min-w-[160px]">
                    <span className="text-[10px] font-semibold uppercase text-ink-muted">Approval reason</span>
                    <input
                      placeholder="e.g. Discontinued course"
                      value={reason}
                      onChange={(ev) => setReason(ev.target.value)}
                      className="mt-1 w-full rounded-[10px] border border-line bg-card px-2.5 py-1.5 text-xs"
                    />
                  </label>
                  <button
                    type="button"
                    disabled={busy || !reason.trim()}
                    onClick={() => submitRefund(e.id)}
                    className="rounded-[10px] bg-rose px-3 py-1.5 text-xs font-semibold text-ink"
                  >
                    {busy ? "Refunding…" : "Approve refund"}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function RecordPaymentCard({ bill, onChanged }: { bill: EnrollmentBill; onChanged: () => void }) {
  const [rupees, setRupees] = useState(String(Math.max(0, Math.floor(bill.balance_due_paise / 200))));
  const [method, setMethod] = useState<PaymentMethod>("upi");
  const [reference, setReference] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(`pay-${bill.enrollment_id.slice(0, 8)}-${Date.now()}`);
  const [result, setResult] = useState<PaymentResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setRupees(String(Math.max(0, bill.balance_due_paise / 100)));
    setIdempotencyKey(`pay-${bill.enrollment_id.slice(0, 8)}-${Date.now()}`);
    setResult(null);
    setError(null);
  }, [bill.enrollment_id, bill.balance_due_paise]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api<PaymentResult>("/money/payments", {
        method: "POST",
        body: {
          enrollment_id: bill.enrollment_id,
          amount_paise: Math.round(Number(rupees) * 100),
          method,
          idempotency_key: idempotencyKey,
          reference: reference || null,
        },
      });
      setResult(res);
      if (!res.duplicate) onChanged();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const inputCls =
    "mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none";

  return (
    <form onSubmit={submit} className="space-y-3.5 rounded-[20px] bg-card p-5 shadow-soft text-sm">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Record receipt</div>
        <h2 className="mt-0.5 text-base font-semibold text-ink">Record payment</h2>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <label className="block">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Amount (₹)</span>
          <input type="number" step="0.01" min="1" required value={rupees} onChange={(e) => setRupees(e.target.value)} className={inputCls} />
        </label>
        <label className="block">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Method</span>
          <select value={method} onChange={(e) => setMethod(e.target.value as PaymentMethod)} className={inputCls}>
            <option value="upi">UPI</option>
            <option value="cash">Cash</option>
            <option value="card">Card</option>
          </select>
        </label>
      </div>
      <label className="block">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Idempotency key</span>
        <input required value={idempotencyKey} onChange={(e) => setIdempotencyKey(e.target.value)} className={`${inputCls} font-mono text-xs`} />
      </label>
      <label className="block">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Reference (optional)</span>
        <input placeholder="UTR / receipt no." value={reference} onChange={(e) => setReference(e.target.value)} className={inputCls} />
      </label>

      <ErrorBox error={error} />

      {result && (
        <div className={`rounded-[14px] p-3 text-xs text-ink ${result.duplicate ? "bg-butter" : "bg-mint"}`}>
          {result.duplicate ? (
            <>
              <b>Duplicate idempotency key:</b> Payment was already recorded once ({result.entry.amount_display}). Returning original receipt.
            </>
          ) : (
            <>
              <b>Payment recorded:</b> {result.entry.amount_display} via {result.entry.method.toUpperCase()}.
            </>
          )}
        </div>
      )}

      <button
        type="submit"
        disabled={busy || bill.balance_due_paise === 0}
        className="w-full rounded-[12px] bg-primary py-2.5 text-sm font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
      >
        {busy ? "Recording…" : "Record payment"}
      </button>
    </form>
  );
}

function GovtFeeCard({ bill, onChanged }: { bill: EnrollmentBill; onChanged: () => void }) {
  const [desc, setDesc] = useState("RTO Learner & Driving Licence Fee");
  const [rupees, setRupees] = useState("500");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/money/enrollments/${bill.enrollment_id}/govt-fees`, {
        method: "POST",
        body: { description: desc, amount_paise: Math.round(Number(rupees) * 100) },
      });
      onChanged();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={add} className="space-y-3 rounded-[20px] bg-card p-5 shadow-soft text-sm">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Pass-through (0% GST)</div>
        <h2 className="mt-0.5 text-base font-semibold text-ink">Add government licence fee</h2>
      </div>
      <input
        required
        value={desc}
        onChange={(e) => setDesc(e.target.value)}
        className="w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink"
      />
      <div className="flex gap-2">
        <input
          type="number"
          min="1"
          required
          value={rupees}
          onChange={(e) => setRupees(e.target.value)}
          className="w-28 rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink"
        />
        <button
          type="submit"
          disabled={busy}
          className="flex-1 rounded-[12px] border border-line bg-cream px-3 py-2 text-xs font-semibold text-ink hover:bg-cream-dark"
        >
          {busy ? "Adding…" : "Add govt fee"}
        </button>
      </div>
      <ErrorBox error={error} />
    </form>
  );
}

function TestReleaseCard({ bill, isOwner, onChanged }: { bill: EnrollmentBill; isOwner: boolean; onChanged: () => void }) {
  const [release, setRelease] = useState<TestRelease | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function checkRelease() {
    setBusy(true);
    setError(null);
    setRelease(null);
    try {
      setRelease(await api<TestRelease>(`/money/enrollments/${bill.enrollment_id}/test-release`, { method: "POST" }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function submitOverride(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/money/enrollments/${bill.enrollment_id}/test-override`, {
        method: "POST",
        body: { reason },
      });
      setReason("");
      onChanged();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 rounded-[20px] bg-card p-5 shadow-soft text-sm">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Test day gate</div>
        <h2 className="mt-0.5 text-base font-semibold text-ink">Test-day vehicle release</h2>
      </div>
      {bill.test_override && (
        <div className="rounded-[12px] bg-butter p-3 text-xs text-ink">
          <b>Owner override logged:</b> {bill.test_override.reason}
        </div>
      )}
      {release?.released && (
        <div className="rounded-[12px] bg-mint p-3 text-xs font-semibold text-ink">
          Vehicle release approved ({release.override ? "via owner override" : "balance cleared"}).
        </div>
      )}
      <ErrorBox error={error} />
      <button
        type="button"
        disabled={busy}
        onClick={checkRelease}
        className="w-full rounded-[12px] bg-primary py-2 text-xs font-semibold text-white hover:bg-primary-hover disabled:opacity-50"
      >
        Release test vehicle
      </button>
      {isOwner && bill.balance_due_paise > 0 && !bill.test_override && (
        <form onSubmit={submitOverride} className="space-y-2 border-t border-line pt-3">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">Owner override (audited)</div>
          <input
            required
            placeholder="Reason for releasing with balance due"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink"
          />
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-[12px] bg-butter py-2 text-xs font-semibold text-ink hover:bg-accent/30"
          >
            Log owner override
          </button>
        </form>
      )}
    </div>
  );
}
