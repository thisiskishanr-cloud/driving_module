"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useVehiclePhoto, type CutoutMeta } from "@/lib/vehiclePhotos";
import { ChevronIcon } from "./icons";

export interface ShowroomSlide {
  key: string;
  /** vehicles.make_model, or null for lessons without a vehicle (theory, simulator). */
  makeModel: string | null;
  registration: string | null;
  vehicleType: string | null;
  /** e.g. "Driving lesson" */
  activity: string;
  /** e.g. "Sun, 20 Dec · 8:00 PM – 9:00 PM" */
  when: string;
}

/* Motion constants: one curve for the track, the wheels, the backdrop and the text, so every
   layer accelerates and brakes together like the reference showroom. */
const EASE = "cubic-bezier(0.65, 0, 0.35, 1)";
const DURATION = 1150; // ms
const TYPE_PARALLAX = 0.55;
/** Length of the longest car we draw full-size (Toyota Yaris, 4425 mm). */
const REFERENCE_LENGTH_MM = 4425; // giant model name travels at 55% of the car's speed

const MAKES = ["maruti", "suzuki", "hyundai", "tata", "honda", "tvs", "toyota", "mahindra", "kia", "polestar", "volvo"];
function splitMakeModel(makeModel: string): { make: string; model: string } {
  const parts = makeModel.trim().split(/\s+/);
  let i = 0;
  while (i < parts.length - 1 && MAKES.includes(parts[i].toLowerCase())) i++;
  return { make: parts.slice(0, i).join(" "), model: parts.slice(i).join(" ") };
}

function backdropWord(s: ShowroomSlide): string {
  if (s.makeModel) return splitMakeModel(s.makeModel).model.toUpperCase();
  return s.activity.split(" ")[0].toUpperCase();
}

export function VehicleShowroom({
  slides,
  index,
  onIndex,
}: {
  slides: ShowroomSlide[];
  index: number;
  onIndex: (i: number) => void;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [entered, setEntered] = useState(false);
  const [drag, setDrag] = useState<number | null>(null);
  const [dir, setDir] = useState<1 | -1>(1);
  const prevIndex = useRef(index);
  const pointer = useRef<{ id: number; x0: number; t0: number; moved: boolean } | null>(null);

  // measure the stage (track maths is done in pixels so drag and wheel roll stay exact)
  useLayoutEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    setWidth(el.getBoundingClientRect().width);
    return () => ro.disconnect();
  }, []);

  // entry: the line-up glides in from the right once the stage has a size
  useEffect(() => {
    if (!width || entered) return;
    const t = window.setTimeout(() => setEntered(true), 80);
    return () => window.clearTimeout(t);
  }, [width, entered]);

  useEffect(() => {
    if (index !== prevIndex.current) setDir(index > prevIndex.current ? 1 : -1);
    prevIndex.current = index;
  }, [index]);

  const go = useCallback(
    (i: number) => {
      const next = Math.max(0, Math.min(slides.length - 1, i));
      if (next !== index) onIndex(next);
    },
    [index, onIndex, slides.length],
  );

  const narrow = width < 560;
  const slotW = width * (narrow ? 0.86 : 0.72);
  const base = (width - slotW) / 2;
  const dragging = drag !== null;
  const trackX = base - index * slotW + (drag ?? 0) + (entered ? 0 : width * 0.75);
  const transition = dragging ? "none" : `transform ${DURATION}ms ${EASE}`;
  const travel = trackX - base; // 0 when slide 0 is centred; negative as we move forward

  // ---- pointer drag (mouse, pen, touch) -----------------------------------------------------
  function onPointerDown(e: React.PointerEvent) {
    if ((e.target as HTMLElement).closest("button,a")) return;
    pointer.current = { id: e.pointerId, x0: e.clientX, t0: performance.now(), moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag(0);
  }
  function onPointerMove(e: React.PointerEvent) {
    const p = pointer.current;
    if (!p || p.id !== e.pointerId) return;
    let dx = e.clientX - p.x0;
    if (Math.abs(dx) > 4) p.moved = true;
    const atEdge = (index === 0 && dx > 0) || (index === slides.length - 1 && dx < 0);
    if (atEdge) dx *= 0.3; // rubber-band past the ends
    setDrag(dx);
  }
  function onPointerUp(e: React.PointerEvent) {
    const p = pointer.current;
    if (!p || p.id !== e.pointerId) return;
    pointer.current = null;
    const dx = drag ?? 0;
    const v = dx / Math.max(1, performance.now() - p.t0); // px per ms
    setDrag(null);
    if (dx < -slotW * 0.16 || v < -0.55) go(index + 1);
    else if (dx > slotW * 0.16 || v > 0.55) go(index - 1);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      go(index + 1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      go(index - 1);
    }
  }

  const active = slides[index];
  const name = active?.makeModel ? splitMakeModel(active.makeModel) : null;

  return (
    <div className="relative">
      <div
        ref={stageRef}
        role="region"
        aria-roledescription="carousel"
        aria-label="Lesson vehicles"
        tabIndex={0}
        onKeyDown={onKeyDown}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        className={`sr-stage relative h-[320px] touch-pan-y select-none overflow-hidden rounded-[26px] outline-none sm:h-[340px] lg:h-[380px] ${
          dragging ? "cursor-grabbing" : "sr-cursor-zone"
        }`}
      >
        {/* layer 1 — giant model name, behind everything, slower than the cars (parallax) */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{ transform: `translate3d(${travel * TYPE_PARALLAX}px,0,0)`, transition }}
        >
          {slides.map((s, i) => (
            <span
              key={s.key}
              className="sr-bigtype absolute top-1/2 -translate-y-[58%] whitespace-nowrap font-semibold leading-none"
              style={{
                left: width * (narrow ? 0.18 : 0.34) + i * slotW * TYPE_PARALLAX,
                fontSize: Math.max(110, width * (narrow ? 0.34 : 0.25)),
                opacity: i === index ? 1 : 0,
                transition: `opacity ${DURATION * 0.8}ms ${EASE}`,
              }}
            >
              {backdropWord(s)}
            </span>
          ))}
        </div>

        {/* layer 2 — studio floor */}
        <div aria-hidden="true" className="sr-floor pointer-events-none absolute inset-x-0 bottom-0 h-[30%]" />

        {/* layer 3 — the cars: the whole line-up glides sideways; neighbours peek at the edges */}
        <div className="absolute inset-0" style={{ transform: `translate3d(${trackX}px,0,0)`, transition }}>
          {slides.map((s, i) => (
            <div
              key={s.key}
              className="absolute inset-y-0"
              style={{ left: i * slotW, width: slotW }}
              aria-hidden={i !== index}
              inert={i !== index}
            >
              <ShowroomCar slide={s} active={i === index} slotW={slotW} travel={travel} transition={transition} />
            </div>
          ))}
        </div>

        {/* layer 4 — vehicle information, top-left, animated with the slide direction */}
        {active && (
          <div
            key={active.key}
            className={`pointer-events-none absolute left-5 top-5 z-10 max-w-[62%] sm:left-8 sm:top-7 ${dir > 0 ? "sr-in-next" : "sr-in-prev"}`}
            aria-live="polite"
          >
            <div className="sr-t1 text-[15px] font-light text-slate-500 sm:text-[19px]">
              {name ? name.make || "Vehicle" : active.activity}
            </div>
            <div className="sr-t2 text-[26px] font-semibold leading-[1.05] tracking-tight text-slate-900 sm:text-[38px]">
              {name ? name.model : active.vehicleType === null ? "Classroom" : "To be assigned"}
            </div>
            <div className="sr-t3 mt-2 text-[13px] text-slate-600 sm:text-[15px]">
              {active.activity}
              <span className="hidden sm:inline">
                {" "}
                <span className="text-slate-400">·</span> {active.when}
              </span>
            </div>
            {active.registration && (
              <div className="sr-t4 mt-3 hidden items-center sm:inline-flex gap-2 rounded-full bg-white/80 px-3 py-1 font-mono text-[11px] tracking-[0.12em] text-slate-600 shadow-[0_4px_14px_-8px_rgb(18_18_20/0.4)]">
                <span className="h-1.5 w-1.5 rounded-full bg-racing" />
                {active.registration}
              </div>
            )}
          </div>
        )}

        {/* layer 5 — progress dashes (bottom-left) and arrows (bottom-right) */}
        {slides.length > 1 && (
          <>
            <div className="absolute bottom-5 left-5 z-10 flex items-center gap-1.5 sm:left-8 sm:gap-2" role="group" aria-label="Choose lesson">
              {slides.map((s, i) => (
                <button
                  key={s.key}
                  type="button"
                  onClick={() => go(i)}
                  aria-label={`Show lesson ${i + 1} of ${slides.length}`}
                  aria-current={i === index ? "true" : undefined}
                  className="group relative h-4 py-[7px]"
                >
                  <span
                    className={`block h-[2px] overflow-hidden rounded-full bg-neutral-300 transition-all duration-700 group-hover:bg-neutral-400 ${
                      i === index ? "w-8 sm:w-12" : "w-3.5 sm:w-6"
                    }`}
                  >
                    {i === index && <span key={`fill-${index}`} className="sr-dash-fill block h-full w-full origin-left bg-racing" />}
                  </span>
                </button>
              ))}
              <span className="ml-2 hidden font-mono text-[11px] tabular-nums text-slate-500 sm:inline">
                {String(index + 1).padStart(2, "0")} / {String(slides.length).padStart(2, "0")}
              </span>
            </div>
            <div className="absolute bottom-4 right-4 z-10 flex gap-2 sm:right-6">
              <StageArrow dir="left" disabled={index === 0} onClick={() => go(index - 1)} />
              <StageArrow dir="right" disabled={index === slides.length - 1} onClick={() => go(index + 1)} />
            </div>
          </>
        )}

        {slides.length > 1 && <DragCursor stageRef={stageRef} pressed={dragging} />}
      </div>
    </div>
  );
}

function StageArrow({ dir, disabled, onClick }: { dir: "left" | "right"; disabled: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={dir === "left" ? "Previous lesson" : "Next lesson"}
      className={`grid h-10 w-10 place-items-center rounded-full transition-all duration-300 hover:scale-105 active:scale-95 disabled:pointer-events-none disabled:opacity-35 ${
        dir === "right"
          ? "ln-red"
          : "bg-white/95 text-onyx shadow-[0_8px_22px_-10px_rgb(18_18_20/0.45)] hover:bg-onyx hover:text-white"
      }`}
    >
      <ChevronIcon dir={dir} className="h-5 w-5" />
    </button>
  );
}

/** One parked car in the line-up, with rolling wheels and ground shadows. */
function ShowroomCar({
  slide,
  active,
  slotW,
  travel,
  transition,
}: {
  slide: ShowroomSlide;
  active: boolean;
  slotW: number;
  travel: number;
  transition: string;
}) {
  const photo = useVehiclePhoto(slide.makeModel);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [ratio, setRatio] = useState<number | null>(null);

  const label = `${slide.makeModel ?? "Vehicle"}${slide.registration ? ` (${slide.registration})` : ""}`;
  const dim = active ? "" : "sr-car--side";

  if (!slide.makeModel) {
    return (
      <SlotMessage
        dim={dim}
        title={slide.vehicleType === null ? "Classroom session" : "Vehicle not assigned yet"}
        body={slide.vehicleType === null ? "No vehicle is needed for this lesson." : "The school will assign a vehicle before the lesson."}
      />
    );
  }
  if (photo.status === "missing" || failed) {
    return <StudioPlaceholder dim={dim} model={slide.makeModel} />;
  }

  if (photo.kind === "cutout" && photo.meta) {
    const m = photo.meta;
    // Cars with a known length are drawn to a common scale, so a small hatchback stands
    // smaller than a longer car beside it (the longest reference car fills the slot).
    const lengthFactor = m.lengthMm ? Math.min(1, m.lengthMm / REFERENCE_LENGTH_MM) : 1;
    const carW = Math.min(slotW * 0.8, 700) * lengthFactor;
    const scale = carW / m.width;
    // Rolling without slipping: angle = distance / outer tyre radius. The nose points left,
    // so moving left (travel decreasing) is driving forward; rotate() follows the travel.
    const degFor = (w: { r: number; tyreR?: number }) => (travel / ((w.tyreR ?? w.r) * scale)) * (180 / Math.PI);
    return (
      <figure
        className={`sr-car absolute bottom-[19%] left-1/2 m-0 -translate-x-1/2 sm:bottom-[15%] ${dim}`}
        style={{ width: carW, aspectRatio: `${m.width} / ${m.height}` }}
      >
        {/* body, wheels and shadows fade in together; nothing shows before the photo loads */}
        <div className={`absolute inset-0 transition-opacity duration-700 ${loaded ? "opacity-100" : "opacity-0"}`}>
          {/* soft ambient shadow + darker contact shadows under each tyre */}
          <div aria-hidden="true" className="sr-shadow absolute -bottom-[7%] left-[3%] h-[16%] w-[94%]" />
          {m.wheels?.map((w) => (
            <div
              key={`c-${w.src}`}
              aria-hidden="true"
              className="sr-contact absolute h-[7%]"
              style={{
                left: `${((w.cx - w.r * 1.15) / m.width) * 100}%`,
                width: `${((w.r * 2.3) / m.width) * 100}%`,
                bottom: "-2.5%",
              }}
            />
          ))}
          <img
            src={photo.src}
            alt={label}
            draggable={false}
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
            className="absolute inset-0 h-full w-full"
          />
          {m.wheels?.map((w) => (
            <img
              key={w.src}
              src={w.src}
              alt=""
              aria-hidden="true"
              draggable={false}
              className="absolute"
              style={{
                left: `${((w.cx - w.r) / m.width) * 100}%`,
                top: `${((w.cy - w.r) / m.height) * 100}%`,
                width: `${((2 * w.r) / m.width) * 100}%`,
                transform: `rotate(${degFor(w)}deg)`,
                transition,
              }}
            />
          ))}
        </div>
      </figure>
    );
  }

  // a genuine photograph with its own background: framed, proportions kept, never cropped
  return (
    <figure className={`sr-car absolute bottom-[14%] left-1/2 m-0 h-[62%] max-w-[88%] -translate-x-1/2 ${dim}`} style={{ aspectRatio: ratio ?? 16 / 9 }}>
      <div aria-hidden="true" className="sr-shadow absolute -bottom-[8%] left-[6%] h-[12%] w-[88%]" />
      <img
        src={photo.src}
        alt={label}
        draggable={false}
        onLoad={(e) => {
          const img = e.currentTarget;
          if (img.naturalWidth && img.naturalHeight) setRatio(img.naturalWidth / img.naturalHeight);
          setLoaded(true);
        }}
        onError={() => setFailed(true)}
        className={`sr-photo h-full w-full rounded-[20px] object-cover transition-opacity duration-700 ${loaded ? "opacity-100" : "opacity-0"}`}
      />
    </figure>
  );
}

/**
 * Shown for a fleet model that has no studio cut-out yet: a neutral line drawing (not a
 * photo of any particular car) on the showroom floor, labelled with the real model name.
 */
function StudioPlaceholder({ model, dim }: { model: string; dim: string }) {
  return (
    <figure className={`sr-car absolute bottom-[19%] left-1/2 m-0 w-[min(76%,560px)] -translate-x-1/2 sm:bottom-[15%] ${dim}`}>
      <div aria-hidden="true" className="sr-shadow absolute -bottom-[6%] left-[6%] h-[14%] w-[88%] opacity-60" />
      <svg viewBox="0 0 600 216" className="relative block w-full" role="img" aria-label={`${model}: studio photo coming soon`}>
        <path
          d="M34 168V140c0-16 12-24 36-28l90-14c40-32 76-48 120-52l150-2c36 0 56 12 76 40l22 28c24 6 38 16 38 34v22h-60a46 46 0 0 0-92 0H186a46 46 0 0 0-92 0Z"
          fill="rgb(255 255 255 / 0.75)"
          stroke="rgb(18 18 20 / 0.16)"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path d="M184 100c32-26 58-38 98-40l138-2c28 0 42 10 58 34Z" fill="rgb(18 18 20 / 0.06)" stroke="rgb(18 18 20 / 0.12)" strokeWidth="1.5" />
        <path d="M330 58v40" stroke="rgb(18 18 20 / 0.12)" strokeWidth="1.5" />
        {[140, 460].map((cx) => (
          <g key={cx}>
            <circle cx={cx} cy="168" r="38" fill="rgb(18 18 20 / 0.82)" />
            <circle cx={cx} cy="168" r="22" fill="#e9e9ec" />
            <circle cx={cx} cy="168" r="5" fill="rgb(18 18 20 / 0.5)" />
          </g>
        ))}
      </svg>
      {!dim && <figcaption className="absolute -top-9 right-0 rounded-full bg-white/85 px-3 py-1 text-[11px] font-medium text-slate-500 shadow-[0_6px_16px_-10px_rgb(18_18_20/0.5)]">
        Studio photo coming soon
      </figcaption>}
    </figure>
  );
}

function SlotMessage({ title, body, dim }: { title: string; body: string; dim: string }) {
  return (
    <div className={`sr-car absolute inset-x-[8%] bottom-[20%] top-[40%] grid place-items-center ${dim}`}>
      <div className="max-w-sm rounded-[20px] bg-white/80 px-6 py-4 text-center shadow-[0_12px_30px_-14px_rgb(18_18_20/0.35)] backdrop-blur">
        <div className="text-base font-semibold text-slate-900">{title}</div>
        <p className="mt-1 text-sm text-slate-500">{body}</p>
      </div>
    </div>
  );
}

/** The reference's black "Drag" disc: trails the pointer over the stage (mouse/pen only). */
function DragCursor({ stageRef, pressed }: { stageRef: React.RefObject<HTMLDivElement | null>; pressed: boolean }) {
  const dot = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    let x = 0,
      y = 0,
      tx = 0,
      ty = 0,
      raf = 0;
    const tick = () => {
      x += (tx - x) * 0.2;
      y += (ty - y) * 0.2;
      if (dot.current) dot.current.style.transform = `translate3d(${x}px,${y}px,0) translate(-50%,-50%)`;
      raf = requestAnimationFrame(tick);
    };
    const move = (e: PointerEvent) => {
      const r = stage.getBoundingClientRect();
      tx = e.clientX - r.left;
      ty = e.clientY - r.top;
      const overControl = !!(e.target as HTMLElement).closest("button,a");
      setVisible(!overControl);
    };
    const enter = (e: PointerEvent) => {
      const r = stage.getBoundingClientRect();
      x = tx = e.clientX - r.left;
      y = ty = e.clientY - r.top;
      setVisible(true);
    };
    const leave = () => setVisible(false);
    stage.addEventListener("pointermove", move);
    stage.addEventListener("pointerenter", enter);
    stage.addEventListener("pointerleave", leave);
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      stage.removeEventListener("pointermove", move);
      stage.removeEventListener("pointerenter", enter);
      stage.removeEventListener("pointerleave", leave);
    };
  }, [stageRef]);

  return (
    <div ref={dot} aria-hidden="true" className="pointer-events-none absolute left-0 top-0 z-20">
      <div
        className={`grid h-16 w-16 place-items-center rounded-full bg-racing text-[11px] font-medium tracking-wide text-white shadow-[0_12px_30px_-8px_rgb(232_38_47/0.7)] transition-[opacity,transform] duration-300 ${
          visible ? "opacity-100" : "opacity-0"
        } ${pressed ? "scale-90" : visible ? "scale-100" : "scale-50"}`}
      >
        Drag
      </div>
    </div>
  );
}
