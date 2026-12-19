"use client";

import { useEffect, useState } from "react";

/**
 * Finds a genuine photo of the exact vehicle model stored in `vehicles.make_model`.
 *
 * 1. Local studio cut-outs (best result): drop a transparent side-profile PNG/WebP into
 *    `frontend/public/vehicles/` and register it below, keyed by make_model in lower case.
 *    These render free-standing on the dashboard floor with a ground shadow.
 * 2. Otherwise the browser looks the exact model up on Wikipedia/Wikimedia Commons (freely
 *    licensed photos) and shows the lead photo of that model's article, credited.
 * 3. If neither finds that model, the UI says so. It never substitutes a different car.
 */
/**
 * Wheels of a cut-out, so the showroom can roll them as the car glides. Values are in the
 * cut-out's own pixels: centre (cx, cy) and the radius r of the separate wheel image.
 */
export interface WheelSpec {
  src: string;
  cx: number;
  cy: number;
  r: number;
  /** Outer tyre radius, for rolling without slipping (defaults to r). */
  tyreR?: number;
}
export interface CutoutMeta {
  width: number;
  height: number;
  /** Which way the car's nose points in the image. */
  facing: "left" | "right";
  /** Real overall length in mm, so different cars are drawn to a common scale. */
  lengthMm?: number;
  wheels?: WheelSpec[];
}

// A plain path is a transparent cut-out; { src, kind: "photo" } is a normal photo with a background.
type LocalPhoto = string | ({ src: string; kind: "cutout" | "photo" } & Partial<{ meta: CutoutMeta }>);
export const LOCAL_VEHICLE_PHOTOS: Record<string, LocalPhoto> = {
  // "hyundai grand i10": "/vehicles/hyundai-grand-i10-side.png",
  // Supplied Toyota Yaris photo, white background removed (car + separately cut wheels).
  "toyota yaris": {
    src: "/vehicles/toyota-yaris.png",
    kind: "cutout",
    meta: {
      width: 676,
      height: 248,
      facing: "left",
      lengthMm: 4425,
      wheels: [
        { src: "/vehicles/toyota-yaris-wheel-front.png", cx: 135.1, cy: 205.2, r: 41 },
        { src: "/vehicles/toyota-yaris-wheel-rear.png", cx: 579.9, cy: 205.4, r: 41 },
      ],
    },
  },
  // Supplied red Maruti Suzuki Swift photo, background removed.
  "maruti suzuki swift": {
    src: "/vehicles/maruti-suzuki-swift.png",
    kind: "cutout",
    meta: {
      width: 451,
      height: 194,
      facing: "left",
      lengthMm: 3850,
      wheels: [
        { src: "/vehicles/maruti-suzuki-swift-wheel-front.png", cx: 89.1, cy: 158.1, r: 31, tyreR: 36.3 },
        { src: "/vehicles/maruti-suzuki-swift-wheel-rear.png", cx: 385.2, cy: 158.3, r: 31, tyreR: 36.5 },
      ],
    },
  },
  // Supplied red Maruti Suzuki S-Presso photo, background removed.
  "maruti suzuki s-presso": {
    src: "/vehicles/maruti-suzuki-s-presso.png",
    kind: "cutout",
    meta: {
      width: 811,
      height: 419,
      facing: "left",
      lengthMm: 3565,
      wheels: [
        { src: "/vehicles/maruti-suzuki-s-presso-wheel-front.png", cx: 131.9, cy: 346.0, r: 58, tyreR: 73.7 },
        { src: "/vehicles/maruti-suzuki-s-presso-wheel-rear.png", cx: 699.3, cy: 341.3, r: 59, tyreR: 76.5 },
      ],
    },
  },
  // Supplied red Maruti Suzuki Alto K10 photo, background removed.
  "maruti suzuki alto k10": {
    src: "/vehicles/maruti-suzuki-alto-k10.png",
    kind: "cutout",
    meta: {
      width: 819,
      height: 370,
      facing: "left",
      lengthMm: 3530,
      wheels: [
        { src: "/vehicles/maruti-suzuki-alto-k10-wheel-front.png", cx: 140.3, cy: 304.8, r: 54, tyreR: 66.2 },
        { src: "/vehicles/maruti-suzuki-alto-k10-wheel-rear.png", cx: 713.8, cy: 298.2, r: 54, tyreR: 66.4 },
      ],
    },
  },
  "toyota etios liva": { src: "/vehicles/toyota-etios-liva.jpg", kind: "photo" },
  "toyota liva": { src: "/vehicles/toyota-etios-liva.jpg", kind: "photo" },
};
// Other spellings of the same models that fleet records commonly use.
for (const [alias, key] of [
  ["maruti swift", "maruti suzuki swift"],
  ["suzuki swift", "maruti suzuki swift"],
  ["maruti suzuki s presso", "maruti suzuki s-presso"],
  ["maruti s-presso", "maruti suzuki s-presso"],
  ["maruti s presso", "maruti suzuki s-presso"],
  ["maruti alto k10", "maruti suzuki alto k10"],
  ["suzuki alto k10", "maruti suzuki alto k10"],
] as const) {
  LOCAL_VEHICLE_PHOTOS[alias] = LOCAL_VEHICLE_PHOTOS[key];
}

export type VehiclePhoto =
  | { status: "loading" }
  | { status: "missing" }
  | {
      status: "ready";
      src: string;
      kind: "cutout" | "photo";
      meta?: CutoutMeta;
      credit?: { label: string; href: string };
    };

// Trim suffixes that are trims/gearboxes, not models ("Tata Tiago AMT" -> "Tata Tiago").
const TRIM_SUFFIX = /\s+(amt|at|mt|cvt|dct|cng|ev|diesel|petrol|automatic|manual)$/i;
export const normaliseModel = (makeModel: string) => makeModel.trim().replace(/\s+/g, " ").replace(TRIM_SUFFIX, "");

const CACHE_KEY = "firstgear.vehiclePhotos.v1";
const memory = new Map<string, VehiclePhoto>();

function readCache(): Record<string, VehiclePhoto> {
  try {
    return JSON.parse(window.sessionStorage.getItem(CACHE_KEY) ?? "{}");
  } catch {
    return {};
  }
}
function writeCache(key: string, value: VehiclePhoto) {
  try {
    const all = readCache();
    all[key] = value;
    window.sessionStorage.setItem(CACHE_KEY, JSON.stringify(all));
  } catch {
    /* storage full or disabled: memory cache still works */
  }
}

interface WikiPage {
  title: string;
  index?: number;
  fullurl?: string;
  thumbnail?: { source: string; width: number; height: number };
}

/** True when the article title names the same model (all words of the model appear in it). */
function sameModel(model: string, title: string) {
  const words = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(" ").filter(Boolean);
  const t = new Set(words(title));
  // Tolerate the maker being dropped from the title (e.g. "Suzuki Dzire" for "Maruti Suzuki Dzire").
  // Generation tags like "6G" are often not in the article title ("Honda Activa").
  const required = words(model).filter((w) => w !== "maruti" && !/^\d+g$/.test(w));
  return required.length > 0 && required.every((w) => t.has(w));
}

async function lookUpWikipedia(model: string, signal: AbortSignal): Promise<VehiclePhoto> {
  const qs = new URLSearchParams({
    action: "query",
    format: "json",
    origin: "*",
    generator: "search",
    gsrsearch: model,
    gsrlimit: "5",
    gsrnamespace: "0",
    prop: "pageimages|info",
    inprop: "url",
    piprop: "thumbnail",
    pithumbsize: "1600",
    pilicense: "free",
  });
  const res = await fetch(`https://en.wikipedia.org/w/api.php?${qs}`, { signal });
  // Rate limits / outages are not an answer about the model: throw so nothing is cached.
  if (!res.ok) throw new Error(`Photo lookup failed (${res.status})`);
  const data = (await res.json()) as { query?: { pages?: Record<string, WikiPage> } };
  const pages = Object.values(data.query?.pages ?? {}).sort((a, b) => (a.index ?? 99) - (b.index ?? 99));
  const hit = pages.find((p) => p.thumbnail && sameModel(model, p.title));
  if (!hit?.thumbnail) return { status: "missing" };
  return {
    status: "ready",
    kind: "photo",
    src: hit.thumbnail.source,
    credit: { label: `Photo: ${hit.title} · Wikipedia`, href: hit.fullurl ?? `https://en.wikipedia.org/wiki/${encodeURIComponent(hit.title)}` },
  };
}

export function useVehiclePhoto(makeModel: string | null | undefined): VehiclePhoto {
  const key = makeModel ? normaliseModel(makeModel).toLowerCase() : "";
  const [photo, setPhoto] = useState<VehiclePhoto>(() => (key ? memory.get(key) ?? { status: "loading" } : { status: "missing" }));

  useEffect(() => {
    if (!key || !makeModel) {
      setPhoto({ status: "missing" });
      return;
    }
    const local = LOCAL_VEHICLE_PHOTOS[makeModel.trim().toLowerCase()] ?? LOCAL_VEHICLE_PHOTOS[key];
    if (local) {
      setPhoto(typeof local === "string" ? { status: "ready", kind: "cutout", src: local } : { status: "ready", ...local });
      return;
    }
    const cached = memory.get(key) ?? readCache()[key];
    if (cached && cached.status !== "loading") {
      memory.set(key, cached);
      setPhoto(cached);
      return;
    }
    setPhoto({ status: "loading" });
    const ctrl = new AbortController();
    lookUpWikipedia(normaliseModel(makeModel), ctrl.signal)
      .then((p) => {
        memory.set(key, p);
        writeCache(key, p);
        setPhoto(p);
      })
      .catch((e) => {
        // Shown as "no photo" for now; not cached, so the next visit tries again.
        if ((e as Error).name !== "AbortError") setPhoto({ status: "missing" });
      });
    return () => ctrl.abort();
  }, [key, makeModel]);

  return photo;
}
