# Vehicle photos for the learner dashboard

The learner dashboard (`/home`) shows a photo of the exact vehicle assigned to each lesson,
matched on `vehicles.make_model`.

**Best result: a studio cut-out per model.** Add a transparent PNG or WebP of the car in side
profile (facing right, roughly 2000×900 px, tyres touching the bottom edge) to this folder,
then register it in `frontend/lib/vehiclePhotos.ts`:

```ts
export const LOCAL_VEHICLE_PHOTOS: Record<string, string> = {
  "hyundai grand i10": "/vehicles/hyundai-grand-i10-side.png",
};
```

The key is `make_model` in lower case. For a normal photo with a background (not a cut-out),
register it as `{ src: "/vehicles/file.jpg", kind: "photo" }`; it is shown as a framed panel. Use images you own or are licensed to use, such as the
manufacturer's press kit or your own photos of your fleet.

Models not listed here fall back to the freely licensed lead photo of that exact model on
Wikipedia, with a credit link. If no photo of that model is found, the dashboard says so; it
never shows a different car.

## Rolling wheels (showroom animation)

A cut-out can also list its wheels so the showroom rolls them while the car glides (see the
`"toyota yaris"` entry): cut each wheel as a square PNG centred on the hub, and give the
centre (`cx`, `cy`) and radius `r` in the cut-out's own pixels, plus the cut-out's `width`,
`height` and which way the car faces. `toyota-yaris.png` is the supplied Yaris photo with its
white background and printed floor shadow removed; the dashboard draws its own shadows.

## Cars currently included

| `vehicles.make_model` (case-insensitive) | Files |
| --- | --- |
| Toyota Yaris | `toyota-yaris*.png` |
| Maruti Suzuki Swift (also "Maruti Swift", "Suzuki Swift") | `maruti-suzuki-swift*.png` |
| Maruti Suzuki S-Presso (also "S Presso", "Maruti S-Presso") | `maruti-suzuki-s-presso*.png` |
| Maruti Suzuki Alto K10 (also "Maruti Alto K10", "Suzuki Alto K10") | `maruti-suzuki-alto-k10*.png` |
| Toyota Etios Liva / Toyota Liva | `toyota-etios-liva.jpg` (framed photo) |

`lengthMm` in `lib/vehiclePhotos.ts` draws every car to a common scale, so smaller cars look smaller next to the Yaris.
