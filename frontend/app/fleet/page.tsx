"use client";

import { useCallback, useEffect, useState } from "react";
import { AddInstructorModal } from "@/components/AddInstructorModal";
import { ErrorBox } from "@/components/ErrorBox";
import { ReassignCard } from "@/components/ReassignList";
import { api } from "@/lib/api";
import { isStaff, useAuth } from "@/lib/auth";
import { istDate, istTime, istToday } from "@/lib/time";
import type {
  Absence,
  AffectedLesson,
  DueBadge,
  Fine,
  FuelLog,
  Instructor,
  QueueItem,
  VehicleCard,
} from "@/lib/types";

type Tab = "vehicles" | "queue" | "fines" | "absences";

const BADGE: Record<DueBadge, { cls: string; text: string }> = {
  ok: { cls: "bg-mist text-ink-muted", text: "OK" },
  due_soon: { cls: "bg-butter text-[#854D0E]", text: "Due soon" },
  expired: { cls: "bg-rose text-[#991B1B]", text: "Expired" },
  due: { cls: "bg-rose text-[#991B1B]", text: "Due" },
  missing: { cls: "bg-cream-dark text-ink-muted", text: "Not recorded" },
};
const SEVERITY: Record<QueueItem["severity"], string> = {
  critical: "bg-rose text-[#991B1B]",
  warning: "bg-butter text-[#854D0E]",
  info: "bg-mist text-ink-muted",
};
const KIND_LABEL: Record<QueueItem["kind"], string> = {
  vehicle_breakdown: "Breakdown",
  instructor_unavailable: "Instructor away",
  fine_unattributed: "Fine",
  fuel_anomaly: "Mileage",
  paper_due: "Papers",
  service_due: "Service",
};

const inr = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const ymd = (d: string) => istDate(`${d}T12:00:00+05:30`);
const input =
  "mt-1 w-full rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-sm text-ink focus:border-primary focus:bg-card focus:outline-none";
const label = "text-xs font-medium text-ink-muted";
const primaryBtn =
  "rounded-[12px] bg-primary px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-primary-hover disabled:opacity-50";
const quietBtn =
  "rounded-[12px] border border-line bg-cream px-3.5 py-2 text-xs font-semibold text-ink transition-colors hover:bg-cream-dark disabled:opacity-50";

export default function FleetPage() {
  const { me } = useAuth();
  const staff = isStaff(me);
  const [tab, setTab] = useState<Tab>("vehicles");
  const [vehicles, setVehicles] = useState<VehicleCard[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [pendingLeaves, setPendingLeaves] = useState(0);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [v, q, a] = await Promise.all([
        api<VehicleCard[]>("/fleet/vehicles"),
        staff ? api<QueueItem[]>("/fleet/queue") : Promise.resolve([] as QueueItem[]),
        staff ? api<Absence[]>("/fleet/absences") : Promise.resolve([] as Absence[]),
      ]);
      setVehicles(v);
      setQueue(q);
      setPendingLeaves(a.filter((x) => x.status === "pending").length);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [staff]);

  useEffect(() => {
    if (me) load();
  }, [me, load, tab]);

  if (!me) return null;
  if (me.role === "learner") {
    return <div className="rounded-[20px] border border-line bg-card p-6 text-sm text-ink-muted">The fleet is managed by the office.</div>;
  }

  const blocked = vehicles.filter((v) => !v.schedulable).length;
  const critical = queue.filter((q) => q.severity === "critical").length;
  const selected = vehicles.find((v) => v.id === selectedId) ?? null;
  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "vehicles", label: "Vehicles" },
    ...(staff
      ? [
          { id: "queue" as Tab, label: "Office queue", badge: queue.length },
          { id: "absences" as Tab, label: "Instructor absences", badge: pendingLeaves },
          { id: "fines" as Tab, label: "Fines" },
        ]
      : []),
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
            {vehicles.length} vehicles · {blocked === 0 ? "all schedulable" : `${blocked} blocked from scheduling`}
          </h1>
          {staff && (
            <p className="mt-1 text-sm text-ink-muted">
              {queue.length === 0
                ? "Office queue is clear."
                : `${queue.length} open item${queue.length === 1 ? "" : "s"} in the office queue${critical ? ` · ${critical} critical` : ""}`}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {staff && (
            <AddInstructorButton onCreated={load} />
          )}
          {staff && (
            <button
              type="button"
              className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink hover:bg-mist"
              onClick={async () => {
                try {
                  await api("/fleet/jobs/run", { method: "POST" });
                  load();
                } catch (e) {
                  setError(e);
                }
              }}
            >
              Run due-date checks
            </button>
          )}
          <button type="button" onClick={load} className={primaryBtn}>
            {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      <div role="tablist" aria-label="Fleet sections" className="flex flex-wrap gap-1 rounded-[14px] border border-line bg-card p-1 sm:w-fit">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex items-center gap-1.5 rounded-[10px] px-3.5 py-1.5 text-sm font-medium transition-colors ${
              tab === t.id ? "bg-primary text-white" : "text-ink-muted hover:bg-cream hover:text-ink"
            }`}
          >
            {t.label}
            {!!t.badge && (
              <span
                className={`rounded-full px-1.5 text-[11px] font-semibold ${tab === t.id ? "bg-white/25 text-white" : "bg-rose text-ink"}`}
              >
                {t.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      <ErrorBox error={error} />

      {tab === "vehicles" && (
        <div className="grid gap-5 lg:grid-cols-[1fr_400px]">
          <div className="grid content-start gap-4 sm:grid-cols-2">
            {vehicles.map((v) => (
              <VehicleTile key={v.id} v={v} active={v.id === selectedId} onSelect={() => setSelectedId(v.id)} />
            ))}
          </div>
          <aside>
            {selected ? (
              <VehiclePanel key={selected.id} v={selected} staff={staff} onChanged={load} onClose={() => setSelectedId(null)} />
            ) : (
              <div className="rounded-[20px] border border-line bg-card p-5 text-sm text-ink-muted">
                <div className={label}>Vehicle record</div>
                <p className="mt-1.5">Select a vehicle for papers, service, fuel log and the breakdown action.</p>
              </div>
            )}
          </aside>
        </div>
      )}
      {tab === "queue" && staff && (
        <QueueView
          items={queue}
          onChanged={load}
          onOpenVehicle={(vid) => {
            setSelectedId(vid);
            setTab("vehicles");
          }}
          onOpenTab={(t) => setTab(t)}
        />
      )}
      {tab === "absences" && staff && <AbsencesView onChanged={load} />}
      {tab === "fines" && staff && <FinesView vehicles={vehicles} onChanged={load} />}
    </div>
  );
}

// =========================================================================================
// Vehicles
// =========================================================================================
function AddInstructorButton({ onCreated }: { onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="rounded-[12px] border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink hover:bg-mist"
      >
        + Add instructor
      </button>
      <AddInstructorModal open={open} onClose={() => setOpen(false)} onCreated={onCreated} />
    </>
  );
}

function Badge({ name, b, detail }: { name: string; b: DueBadge; detail?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-ink ${BADGE[b].cls}`}
      title={detail}
    >
      {name}: {BADGE[b].text}
    </span>
  );
}

function VehicleTile({ v, active, onSelect }: { v: VehicleCard; active: boolean; onSelect: () => void }) {
  const broken = v.profile?.status === "broken_down";
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`rounded-[20px] border border-line bg-card p-5 text-left transition-colors hover:border-ink/30 ${
        active ? "ring-2 ring-accent ring-offset-2 ring-offset-cream" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-base font-semibold tracking-tight text-ink">{v.registration_number}</div>
          <div className="text-xs text-ink-muted">
            {v.make_model} · {v.vehicle_type === "car" ? "Car" : "Two-wheeler"} · {v.transmission}
          </div>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
            broken || !v.schedulable ? "bg-rose text-[#991B1B]" : "border border-line bg-mist text-ink-muted"
          }`}
        >
          {broken ? "Broken down" : v.schedulable ? "Schedulable" : "Blocked"}
        </span>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        <Badge name="Insurance" b={v.badges.insurance} detail={ymd(v.insurance_expires_on)} />
        <Badge name="Fitness" b={v.badges.fitness} detail={v.profile ? ymd(v.profile.fitness_expires_on) : undefined} />
        <Badge name="PUC" b={v.badges.puc} detail={v.profile ? ymd(v.profile.puc_expires_on) : undefined} />
        <Badge name="Service" b={v.badges.service} detail={v.profile ? `${ymd(v.profile.service_due_on)} / ${v.profile.service_due_km} km` : undefined} />
      </div>
      {v.blocked && <p className="mt-3 rounded-[12px] bg-cream p-2.5 text-xs text-ink">{v.blocked.message}</p>}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted">
        <span>{v.profile ? `${v.profile.odometer_km.toLocaleString("en-IN")} km` : "Odometer —"}</span>
        <span>{v.last_km_per_litre ? `${v.last_km_per_litre} km/l last fill` : "No mileage yet"}</span>
        <span>{v.upcoming_lessons} upcoming lesson{v.upcoming_lessons === 1 ? "" : "s"}</span>
        {v.open_items > 0 && <span className="font-semibold text-ink">{v.open_items} open alert{v.open_items === 1 ? "" : "s"}</span>}
      </div>
    </button>
  );
}

function VehiclePanel({ v, staff, onChanged, onClose }: { v: VehicleCard; staff: boolean; onChanged: () => void; onClose: () => void }) {
  const [fuel, setFuel] = useState<FuelLog[]>([]);
  const [affected, setAffected] = useState<AffectedLesson[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const broken = v.profile?.status === "broken_down";

  const loadFuel = useCallback(() => api<FuelLog[]>(`/fleet/vehicles/${v.id}/fuel`).then(setFuel).catch(setError), [v.id]);
  const loadAffected = useCallback(
    () => api<AffectedLesson[]>(`/fleet/vehicles/${v.id}/affected-lessons`).then(setAffected).catch(setError),
    [v.id],
  );
  useEffect(() => {
    loadFuel();
    if (staff && broken) loadAffected();
  }, [loadFuel, loadAffected, staff, broken]);

  async function post(path: string, body: object, after?: () => void) {
    setBusy(true);
    setError(null);
    try {
      await api(`/fleet/vehicles/${v.id}/${path}`, { method: path === "papers" ? "PUT" : "POST", body });
      onChanged();
      after?.();
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4 rounded-[20px] border border-line bg-card p-5 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className={label}>Vehicle record</div>
          <div className="mt-0.5 text-lg font-semibold text-ink">{v.registration_number}</div>
          <div className="text-xs text-ink-muted">{v.make_model}</div>
        </div>
        <button type="button" onClick={onClose} aria-label="Close vehicle record" className="rounded-[10px] p-1.5 text-ink-muted hover:bg-cream hover:text-ink">
          ✕
        </button>
      </div>

      <section className={`rounded-[16px] p-4 ${broken ? "bg-rose/60" : "bg-cream"}`}>
        <div className={label}>{broken ? "Reported broken down" : "Report breakdown / issue"}</div>
        {broken ? (
          <>
            <p className="mt-1 text-xs text-ink">
              Since {istDate(v.profile!.unavailable_since!)} {istTime(v.profile!.unavailable_since!)} · {v.profile!.unavailable_reason}
            </p>
            {staff && <RestoreForm busy={busy} onSubmit={(note) => post("restore", { note }, () => setAffected(null))} />}
          </>
        ) : (
          <BreakdownForm
            busy={busy}
            disabled={!v.profile}
            onSubmit={(reason) => post("breakdown", { reason }, staff ? loadAffected : undefined)}
          />
        )}
      </section>

      {staff && broken && affected && (
        <section className="space-y-2">
          <div className={label}>Upcoming lessons on this vehicle ({affected.length})</div>
          {affected.length === 0 && <p className="text-xs text-ink-muted">No upcoming lessons to move.</p>}
          {affected.map((a) => (
            <ReassignCard
              key={a.lesson_id}
              lesson={a}
              show="vehicles"
              reason={`${v.registration_number} broke down`}
              onDone={() => {
                onChanged();
                loadAffected();
              }}
            />
          ))}
        </section>
      )}

      <ErrorBox error={error} />

      {staff && (
        <PapersForm
          key={`papers-${v.id}-${v.profile?.fitness_expires_on ?? ""}-${v.profile?.puc_expires_on ?? ""}-${v.profile?.service_due_on ?? ""}-${v.profile?.service_due_km ?? ""}`}
          v={v}
          busy={busy}
          onSubmit={(body) => post("papers", body)}
        />
      )}
      {staff && v.profile && <ServiceForm key={`service-${v.id}-${v.profile.odometer_km}`} v={v} busy={busy} onSubmit={(body) => post("service", body)} />}
      {v.profile && <FuelForm v={v} busy={busy} onSubmit={(body) => post("fuel", body, loadFuel)} />}

      <section>
        <div className={label}>Fuel log</div>
        {fuel.length === 0 ? (
          <p className="mt-1.5 text-xs text-ink-muted">No fills recorded.</p>
        ) : (
          <ul className="mt-1.5 divide-y divide-line">
            {fuel.map((f) => (
              <li key={f.id} className="flex items-start justify-between gap-2 py-2 text-xs">
                <div>
                  <div className="font-medium text-ink">
                    {istDate(f.filled_at)} · {f.litres} l · {f.odometer_km.toLocaleString("en-IN")} km
                  </div>
                  {f.anomaly && <div className="mt-0.5 text-[11px] text-ink-muted">{f.anomaly_reason}</div>}
                </div>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold text-ink ${f.anomaly ? "bg-rose" : f.km_per_litre ? "bg-mint" : "bg-cream-dark"}`}>
                  {f.km_per_litre ? `${f.km_per_litre} km/l` : "first fill"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function BreakdownForm({ busy, disabled, onSubmit }: { busy: boolean; disabled: boolean; onSubmit: (reason: string) => Promise<boolean> }) {
  const [reason, setReason] = useState("");
  return (
    <form
      className="mt-2 flex gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await onSubmit(reason)) setReason("");
      }}
    >
      <input
        aria-label="Breakdown reason"
        placeholder={disabled ? "Record papers first" : "What happened? e.g. clutch failure"}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        minLength={3}
        required
        disabled={disabled}
        className="min-w-0 flex-1 rounded-[12px] border border-line bg-card px-3 py-2 text-xs text-ink focus:border-primary focus:outline-none"
      />
      <button disabled={busy || disabled} className="shrink-0 rounded-[12px] bg-ink px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-50">
        Report breakdown
      </button>
    </form>
  );
}

function RestoreForm({ busy, onSubmit }: { busy: boolean; onSubmit: (note: string) => Promise<boolean> }) {
  const [note, setNote] = useState("");
  return (
    <form
      className="mt-2 flex gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(note);
      }}
    >
      <input
        aria-label="Repair note"
        placeholder="Repair note, e.g. clutch plate replaced"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        minLength={3}
        required
        className="min-w-0 flex-1 rounded-[12px] border border-line bg-card px-3 py-2 text-xs text-ink focus:border-primary focus:outline-none"
      />
      <button disabled={busy} className={primaryBtn}>
        Back in service
      </button>
    </form>
  );
}

function PapersForm({ v, busy, onSubmit }: { v: VehicleCard; busy: boolean; onSubmit: (b: object) => Promise<boolean> }) {
  const p = v.profile;
  const [f, setF] = useState({
    fitness_expires_on: p?.fitness_expires_on ?? "",
    puc_expires_on: p?.puc_expires_on ?? "",
    service_due_on: p?.service_due_on ?? "",
    service_due_km: p ? String(p.service_due_km) : "",
  });
  return (
    <details className="rounded-[16px] border border-line p-4" open={!p}>
      <summary className={`${label} cursor-pointer`}>Papers &amp; service plan</summary>
      <form
        className="mt-3 grid grid-cols-2 gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit({ ...f, service_due_km: Number(f.service_due_km) });
        }}
      >
        <label className="col-span-2 text-xs text-ink-muted">
          Insurance valid until <b className="text-ink">{ymd(v.insurance_expires_on)}</b> (renewed by the owner)
        </label>
        {(
          [
            ["fitness_expires_on", "Fitness until"],
            ["puc_expires_on", "PUC until"],
            ["service_due_on", "Service due on"],
          ] as const
        ).map(([k, l]) => (
          <label key={k} className="block">
            <span className={label}>{l}</span>
            <input type="date" required value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} className={input} />
          </label>
        ))}
        <label className="block">
          <span className={label}>Service due at km</span>
          <input type="number" min={1} required value={f.service_due_km} onChange={(e) => setF({ ...f, service_due_km: e.target.value })} className={input} />
        </label>
        <div className="col-span-2">
          <button disabled={busy} className={primaryBtn}>
            Save papers
          </button>
        </div>
      </form>
    </details>
  );
}

function ServiceForm({ v, busy, onSubmit }: { v: VehicleCard; busy: boolean; onSubmit: (b: object) => Promise<boolean> }) {
  const [f, setF] = useState({ serviced_on: istToday(), odometer_km: String(v.profile!.odometer_km), next_due_on: "", next_due_km: "" });
  return (
    <details className="rounded-[16px] border border-line p-4">
      <summary className={`${label} cursor-pointer`}>Record a service</summary>
      <form
        className="mt-3 grid grid-cols-2 gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit({ ...f, odometer_km: Number(f.odometer_km), next_due_km: Number(f.next_due_km) });
        }}
      >
        <label className="block">
          <span className={label}>Serviced on</span>
          <input type="date" required value={f.serviced_on} onChange={(e) => setF({ ...f, serviced_on: e.target.value })} className={input} />
        </label>
        <label className="block">
          <span className={label}>Odometer km</span>
          <input type="number" required value={f.odometer_km} onChange={(e) => setF({ ...f, odometer_km: e.target.value })} className={input} />
        </label>
        <label className="block">
          <span className={label}>Next due on</span>
          <input type="date" required value={f.next_due_on} onChange={(e) => setF({ ...f, next_due_on: e.target.value })} className={input} />
        </label>
        <label className="block">
          <span className={label}>Next due at km</span>
          <input type="number" required value={f.next_due_km} onChange={(e) => setF({ ...f, next_due_km: e.target.value })} className={input} />
        </label>
        <div className="col-span-2">
          <button disabled={busy} className={quietBtn}>
            Save service
          </button>
        </div>
      </form>
    </details>
  );
}

function FuelForm({ v, busy, onSubmit }: { v: VehicleCard; busy: boolean; onSubmit: (b: object) => Promise<boolean> }) {
  const [f, setF] = useState({ litres: "", odometer_km: "", amount: "" });
  return (
    <form
      className="grid grid-cols-3 gap-2 rounded-[16px] bg-cream p-4"
      onSubmit={async (e) => {
        e.preventDefault();
        const ok = await onSubmit({ litres: f.litres, odometer_km: Number(f.odometer_km), amount_paise: Math.round(Number(f.amount) * 100) });
        if (ok) setF({ litres: "", odometer_km: "", amount: "" });
      }}
    >
      <div className={`${label} col-span-3`}>Log fuel (odometer required)</div>
      <input aria-label="Litres" placeholder="Litres" inputMode="decimal" required value={f.litres} onChange={(e) => setF({ ...f, litres: e.target.value })} className={input} />
      <input
        aria-label="Odometer km"
        placeholder={`Odometer ≥ ${v.profile!.odometer_km}`}
        type="number"
        required
        value={f.odometer_km}
        onChange={(e) => setF({ ...f, odometer_km: e.target.value })}
        className={input}
      />
      <input aria-label="Amount in rupees" placeholder="₹ amount" inputMode="decimal" required value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} className={input} />
      <div className="col-span-3">
        <button disabled={busy} className={primaryBtn}>
          Add fill
        </button>
      </div>
    </form>
  );
}

// =========================================================================================
// Office queue
// =========================================================================================
function QueueView({
  items,
  onChanged,
  onOpenVehicle,
  onOpenTab,
}: {
  items: QueueItem[];
  onChanged: () => void;
  onOpenVehicle: (vehicleId: string) => void;
  onOpenTab: (tab: Tab) => void;
}) {
  if (items.length === 0) {
    return (
      <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">
        Nothing waiting for the office. Breakdowns, absences, untraced fines and due dates land here.
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {items.map((it) => (
        <QueueRow key={it.id} item={it} onChanged={onChanged} onOpenVehicle={onOpenVehicle} onOpenTab={onOpenTab} />
      ))}
    </div>
  );
}

function QueueRow({
  item,
  onChanged,
  onOpenVehicle,
  onOpenTab,
}: {
  item: QueueItem;
  onChanged: () => void;
  onOpenVehicle: (vehicleId: string) => void;
  onOpenTab: (tab: Tab) => void;
}) {
  const [options, setOptions] = useState<AffectedLesson | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<unknown>(null);
  const lessonItem = item.lesson_id && (item.kind === "vehicle_breakdown" || item.kind === "instructor_unavailable");

  async function showOptions() {
    setError(null);
    try {
      setOptions(await api<AffectedLesson>(`/fleet/lessons/${item.lesson_id}/suggestions`));
    } catch (e) {
      setError(e);
    }
  }
  async function resolve(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api(`/fleet/queue/${item.id}/resolve`, { method: "POST", body: { resolution: note } });
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="rounded-[20px] border border-line bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize text-ink ${SEVERITY[item.severity]}`}>
              {item.severity}
            </span>
            <span className="rounded-full bg-cream px-2.5 py-0.5 text-[11px] font-semibold text-ink">{KIND_LABEL[item.kind]}</span>
            <span className="text-[11px] text-ink-muted">
              {istDate(item.created_at)} {istTime(item.created_at)}
            </span>
          </div>
          <div className="mt-1.5 text-sm font-semibold text-ink">{item.title}</div>
          <p className="mt-0.5 text-xs text-ink-muted">{item.detail}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {item.vehicle_id && (
            <button type="button" onClick={() => onOpenVehicle(item.vehicle_id!)} className={quietBtn}>
              Open vehicle
            </button>
          )}
          {item.kind === "instructor_unavailable" && (
            <button type="button" onClick={() => onOpenTab("absences")} className={quietBtn}>
              Open absences
            </button>
          )}
          {item.kind === "fine_unattributed" && (
            <button type="button" onClick={() => onOpenTab("fines")} className={quietBtn}>
              Open fines
            </button>
          )}
          {lessonItem && !options && (
            <button type="button" onClick={showOptions} className={primaryBtn}>
              Show replacements
            </button>
          )}
        </div>
      </div>
      {options && (
        <div className="mt-3">
          <ReassignCard
            lesson={options}
            show={item.kind === "vehicle_breakdown" ? "vehicles" : "instructors"}
            reason={item.kind === "vehicle_breakdown" ? "Vehicle broke down" : "Instructor unavailable"}
            onDone={onChanged}
          />
        </div>
      )}
      <form onSubmit={resolve} className="mt-3 flex gap-2">
        <input
          aria-label="Resolution note"
          placeholder="Resolution note (who handled it, what was done)"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          minLength={3}
          required
          className="min-w-0 flex-1 rounded-[12px] border border-line bg-cream/40 px-3 py-2 text-xs text-ink focus:border-primary focus:bg-card focus:outline-none"
        />
        <button className={quietBtn}>Resolve</button>
      </form>
      <div className="mt-2">
        <ErrorBox error={error} />
      </div>
    </div>
  );
}

// =========================================================================================
// Instructor absences
// =========================================================================================
function AbsencesView({ onChanged }: { onChanged: () => void }) {
  const [instructors, setInstructors] = useState<Instructor[]>([]);
  const [absences, setAbsences] = useState<Absence[]>([]);
  const [affected, setAffected] = useState<Record<string, AffectedLesson[]>>({});
  const [f, setF] = useState({ instructor_id: "", day: istToday(1), from: "06:00", to: "20:00", reason: "" });
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    try {
      const [i, a] = await Promise.all([api<Instructor[]>("/instructors"), api<Absence[]>("/fleet/absences")]);
      setInstructors(i);
      setAbsences(a);
      setF((cur) => ({ ...cur, instructor_id: cur.instructor_id || i[0]?.id || "" }));
      const lists = await Promise.all(
        a.map((x) =>
          x.status === "approved"
            ? api<AffectedLesson[]>(`/fleet/absences/${x.id}/affected-lessons`)
            : Promise.resolve([] as AffectedLesson[]),
        ),
      );
      setAffected(Object.fromEntries(a.map((x, k) => [x.id, lists[k]])));
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function decide(id: string, action: "approve" | "reject") {
    setError(null);
    try {
      await api(`/fleet/absences/${id}/${action}`, { method: "POST" });
      await load();
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  async function removeAbsence(id: string) {
    setError(null);
    try {
      await api(`/fleet/absences/${id}`, { method: "DELETE" });
      await load();
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api(`/fleet/instructors/${f.instructor_id}/absences`, {
        method: "POST",
        body: { starts_at: `${f.day}T${f.from}:00+05:30`, ends_at: `${f.day}T${f.to}:00+05:30`, reason: f.reason },
      });
      setF({ ...f, reason: "" });
      await load();
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
      <form onSubmit={submit} className="space-y-3 rounded-[20px] border border-line bg-card p-5">
        <div className={label}>Report instructor unavailable</div>
        <select aria-label="Instructor" value={f.instructor_id} onChange={(e) => setF({ ...f, instructor_id: e.target.value })} className={input}>
          {instructors.map((i) => (
            <option key={i.id} value={i.id}>
              {i.full_name}
            </option>
          ))}
        </select>
        <input aria-label="Date" type="date" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })} className={input} />
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="From" type="time" value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} className={input} />
          <input aria-label="To" type="time" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} className={input} />
        </div>
        <input aria-label="Reason" placeholder="Reason, e.g. fever" required minLength={3} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} className={input} />
        <button className={primaryBtn}>Report absence</button>
        <p className="text-[11px] text-ink-muted">
          Blocks new bookings at once. Every affected lesson goes to the office queue until it is reassigned or cancelled.
        </p>
        <ErrorBox error={error} />
      </form>
      <div className="space-y-4">
        {absences.length === 0 && (
          <div className="rounded-[20px] border border-line bg-card p-8 text-center text-sm text-ink-muted">No upcoming absences.</div>
        )}
        {absences.map((a) => (
          <div key={a.id} className="space-y-3 rounded-[20px] border border-line bg-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-ink">{a.instructor_name}</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    a.status === "pending"
                      ? "bg-butter text-[#854D0E]"
                      : a.status === "rejected"
                        ? "bg-rose text-[#991B1B]"
                        : "bg-mint text-[#166534]"
                  }`}
                >
                  {a.status === "pending" ? "Pending approval" : a.status === "rejected" ? "Rejected" : "Approved"}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-ink-muted">
                  {istDate(a.starts_at)} {istTime(a.starts_at)} – {istTime(a.ends_at)} · {a.reason}
                </span>
                <button
                  type="button"
                  onClick={() => removeAbsence(a.id)}
                  className="rounded-[8px] border border-line bg-card px-2.5 py-1 text-[11px] font-medium text-ink-muted hover:bg-rose hover:text-[#991B1B]"
                  title="Remove absence if instructor is present"
                >
                  Mark present / Delete
                </button>
              </div>
            </div>
            {a.status === "pending" ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-line bg-mist/60 px-3.5 py-2.5">
                <span className="text-xs text-ink-muted">
                  Not yet active in scheduling. Approving blocks bookings and flags affected lessons.
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => decide(a.id, "approve")}
                    className="rounded-[10px] bg-primary px-3 py-1.5 text-xs font-semibold text-white hover:bg-primary-hover"
                  >
                    Approve leave
                  </button>
                  <button
                    type="button"
                    onClick={() => decide(a.id, "reject")}
                    className="rounded-[10px] border border-line bg-card px-3 py-1.5 text-xs font-medium text-ink hover:bg-cream"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ) : a.status === "rejected" ? null : (affected[a.id] ?? []).length === 0 ? (
              <p className="text-xs text-ink-muted">No lessons left to reassign.</p>
            ) : (
              affected[a.id].map((l) => (
                <ReassignCard
                  key={l.lesson_id}
                  lesson={l}
                  show="instructors"
                  reason={`${a.instructor_name} unavailable`}
                  onDone={() => {
                    load();
                    onChanged();
                  }}
                />
              ))
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// =========================================================================================
// Fines
// =========================================================================================
function FinesView({ vehicles, onChanged }: { vehicles: VehicleCard[]; onChanged: () => void }) {
  const [fines, setFines] = useState<Fine[]>([]);
  const [f, setF] = useState({ vehicle_id: "", day: istToday(), time: "10:00", amount: "500", offence: "", challan: "" });
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => api<Fine[]>("/fleet/fines").then(setFines).catch(setError), []);
  useEffect(() => {
    load();
  }, [load]);
  const vehicleId = f.vehicle_id || vehicles[0]?.id || "";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api("/fleet/fines", {
        method: "POST",
        body: {
          vehicle_id: vehicleId,
          occurred_at: `${f.day}T${f.time}:00+05:30`,
          amount_paise: Math.round(Number(f.amount) * 100),
          offence: f.offence,
          challan_number: f.challan,
        },
      });
      setF({ ...f, offence: "", challan: "" });
      load();
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
      <form onSubmit={submit} className="space-y-3 rounded-[20px] border border-line bg-card p-5">
        <div className={label}>Enter a fine (challan)</div>
        <select aria-label="Vehicle" value={vehicleId} onChange={(e) => setF({ ...f, vehicle_id: e.target.value })} className={input}>
          {vehicles.map((v) => (
            <option key={v.id} value={v.id}>
              {v.registration_number} · {v.make_model}
            </option>
          ))}
        </select>
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="Date" type="date" value={f.day} onChange={(e) => setF({ ...f, day: e.target.value })} className={input} />
          <input aria-label="Time" type="time" value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} className={input} />
        </div>
        <input aria-label="Offence" placeholder="Offence" required minLength={3} value={f.offence} onChange={(e) => setF({ ...f, offence: e.target.value })} className={input} />
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="Challan number" placeholder="Challan no." required minLength={3} value={f.challan} onChange={(e) => setF({ ...f, challan: e.target.value })} className={input} />
          <input aria-label="Amount in rupees" placeholder="₹" inputMode="decimal" required value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} className={input} />
        </div>
        <button className={primaryBtn}>Trace &amp; record</button>
        <p className="text-[11px] text-ink-muted">
          Traced to the lesson that had the vehicle at that minute. If none did, it goes to the office queue — never guessed.
        </p>
        <ErrorBox error={error} />
      </form>
      <div className="overflow-hidden rounded-[20px] border border-line bg-card">
        <table className="w-full text-left text-xs">
          <thead className="bg-cream text-xs font-medium text-ink-muted">
            <tr>
              <th className="px-4 py-2.5 font-semibold">When</th>
              <th className="px-4 py-2.5 font-semibold">Vehicle</th>
              <th className="px-4 py-2.5 font-semibold">Offence</th>
              <th className="px-4 py-2.5 font-semibold">Traced to</th>
              <th className="px-4 py-2.5 text-right font-semibold">Amount</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {fines.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-ink-muted">
                  No fines recorded.
                </td>
              </tr>
            )}
            {fines.map((x) => (
              <tr key={x.id}>
                <td className="px-4 py-2.5 text-ink">
                  {istDate(x.occurred_at)} {istTime(x.occurred_at)}
                  <div className="text-[11px] text-ink-muted">{x.challan_number}</div>
                </td>
                <td className="px-4 py-2.5 text-ink">{x.vehicle_registration}</td>
                <td className="px-4 py-2.5 text-ink">{x.offence}</td>
                <td className="px-4 py-2.5">
                  {x.status === "attributed" ? (
                    <span className="rounded-full bg-mint px-2.5 py-0.5 font-semibold text-ink">
                      {x.instructor_name}
                      {x.learner_name ? ` + ${x.learner_name}` : ""}
                    </span>
                  ) : (
                    <span className="rounded-full bg-rose px-2.5 py-0.5 font-semibold text-ink">No lesson · office to trace</span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-ink">{inr(x.amount_paise)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
