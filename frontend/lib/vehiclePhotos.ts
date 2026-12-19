"use client";

import { useMemo } from "react";

/**
 * Studio images of the vehicle models stored in `vehicles.make_model`.
 *
 * Drop a transparent side-profile cut-out into `frontend/public/vehicles/` (make one with
 * `tools/vehicle-cutout/cutout.py`) and register it below, keyed by make_model in lower case.
 * A model with no cut-out shows a neutral placeholder; a different car is never substituted.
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
export type LocalPhoto = string | ({ src: string; kind: "cutout" | "photo" } & Partial<{ meta: CutoutMeta }>);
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
  "maruti suzuki dzire": {
    src: "/vehicles/maruti-suzuki-dzire.png",
    kind: "cutout",
    meta: { width: 820, height: 316, facing: "left", lengthMm: 3995 },
  },
  "maruti suzuki baleno": {
    src: "/vehicles/maruti-suzuki-baleno.png",
    kind: "cutout",
    meta: { width: 820, height: 341, facing: "left", lengthMm: 3990 },
  },
  "hyundai grand i10": {
    src: "/vehicles/hyundai-grand-i10.png",
    kind: "cutout",
    meta: { width: 790, height: 346, facing: "left", lengthMm: 3815 },
  },
  "tata tiago": {
    src: "/vehicles/tata-tiago.png",
    kind: "cutout",
    meta: { width: 780, height: 323, facing: "left", lengthMm: 3765 },
  },
};
// Other spellings of the same models that fleet records commonly use.
for (const [alias, key] of [
  ["maruti swift", "maruti suzuki swift"],
  ["suzuki swift", "maruti suzuki swift"],
  ["maruti dzire", "maruti suzuki dzire"],
  ["suzuki dzire", "maruti suzuki dzire"],
  ["swift dzire", "maruti suzuki dzire"],
  ["maruti baleno", "maruti suzuki baleno"],
  ["suzuki baleno", "maruti suzuki baleno"],
  ["grand i10", "hyundai grand i10"],
  ["hyundai i10", "hyundai grand i10"],
  ["tiago", "tata tiago"],
  ["maruti suzuki s presso", "maruti suzuki s-presso"],
  ["maruti s-presso", "maruti suzuki s-presso"],
  ["maruti s presso", "maruti suzuki s-presso"],
  ["maruti alto k10", "maruti suzuki alto k10"],
  ["suzuki alto k10", "maruti suzuki alto k10"],
] as const) {
  LOCAL_VEHICLE_PHOTOS[alias] = LOCAL_VEHICLE_PHOTOS[key];
}

export type VehiclePhoto =
  | { status: "missing" }
  | { status: "ready"; src: string; kind: "cutout" | "photo"; meta?: CutoutMeta };

// Trim suffixes that are trims/gearboxes, not models ("Tata Tiago AMT" -> "Tata Tiago").
const TRIM_SUFFIX = /\s+(amt|at|mt|cvt|dct|cng|ev|diesel|petrol|automatic|manual)$/i;
export const normaliseModel = (makeModel: string) => makeModel.trim().replace(/\s+/g, " ").replace(TRIM_SUFFIX, "");

/** Lower-case words, with the spellings fleets use for the same model folded together. */
function words(s: string): string[] {
  return s
    .toLowerCase()
    .replace(/s[\s-]?presso/g, "spresso")
    .replace(/[^a-z0-9]+/g, " ")
    .split(" ")
    .filter(Boolean);
}
const MAKERS = new Set(["maruti", "suzuki", "toyota", "hyundai", "tata", "honda", "mahindra", "kia"]);
/** Words that turn a matching name into a different car ("Swift Dzire", "Yaris Cross", "Alto 800"). */
const DIFFERENT_CAR = new Set(["dzire", "cross", "800", "sedan"]);

/**
 * Finds the studio cut-out for a fleet vehicle's make_model. Exact names match first; otherwise
 * every model word of a registered car must appear in the name ("Toyota Yaris VX CVT" -> Yaris,
 * "Swift VXi" -> Swift), and names that describe a different car never match.
 */
export function findLocalPhoto(makeModel: string): LocalPhoto | undefined {
  const exact = LOCAL_VEHICLE_PHOTOS[makeModel.trim().toLowerCase()] ?? LOCAL_VEHICLE_PHOTOS[normaliseModel(makeModel).toLowerCase()];
  if (exact) return exact;
  const have = new Set(words(makeModel));
  let best: { photo: LocalPhoto; score: number } | undefined;
  for (const [key, photo] of Object.entries(LOCAL_VEHICLE_PHOTOS)) {
    const model = words(key).filter((w) => !MAKERS.has(w));
    if (model.length === 0 || !model.every((w) => have.has(w))) continue;
    if ([...have].some((w) => DIFFERENT_CAR.has(w) && !model.includes(w))) continue;
    if (!best || model.length > best.score) best = { photo, score: model.length };
  }
  return best?.photo;
}

/**
 * The clean studio image for a vehicle, from the cut-outs bundled in public/vehicles only.
 * There is no internet lookup: a model without a cut-out shows a neutral placeholder instead
 * of a random photo.
 */
export function useVehiclePhoto(makeModel: string | null | undefined): VehiclePhoto {
  return useMemo(() => {
    if (!makeModel) return { status: "missing" };
    const local = findLocalPhoto(makeModel);
    if (!local) return { status: "missing" };
    return typeof local === "string" ? { status: "ready", kind: "cutout", src: local } : { status: "ready", ...local };
  }, [makeModel]);
}
