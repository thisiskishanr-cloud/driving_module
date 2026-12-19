# Vehicle cut-out tool

Turns a side-on photo of a car into the clean, background-free image (plus separate wheels
that roll) used by the learner dashboard showroom. Offline tool only; the app never runs it.

## 1. Get a good photo

- Exact side view, nose pointing **left**, whole car in frame.
- Plain light background (white or light grey studio). Manufacturer "colour" pages and
  car-dealer side-view shots work well.
- At least ~800 px wide.

## 2. Run it

```bash
cd tools/vehicle-cutout
python3 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# rough front-wheel centre, rear-wheel centre and tyre radius, in pixels of the photo
# (open the photo in Paint / Preview and hover over the wheel hubs to read them)
python3 cutout.py dzire.jpg ../../frontend/public/vehicles/maruti-suzuki-dzire 190,440 760,436 70
```

Open `maruti-suzuki-dzire-preview.png` (written in this folder) and check it. If a grey floor
shadow is left under the car, run again with one more number: the photo's pixel row just
below the lowest body panel, e.g. `... 760,436 70 453`.

## 3. Register it

Add an entry to `LOCAL_VEHICLE_PHOTOS` in `frontend/lib/vehiclePhotos.ts`, keyed by the
vehicle's `make_model` in lower case, copying `width`, `height` and the wheel numbers from the
printed JSON (`r` -> `r`, `tyre_r` -> `tyreR`), plus the car's real length in mm:

```ts
"maruti suzuki dzire": {
  src: "/vehicles/maruti-suzuki-dzire.png",
  kind: "cutout",
  meta: {
    width: 830, height: 300, facing: "left", lengthMm: 3995,
    wheels: [
      { src: "/vehicles/maruti-suzuki-dzire-wheel-front.png", cx: 131.9, cy: 246.0, r: 58, tyreR: 73.7 },
      { src: "/vehicles/maruti-suzuki-dzire-wheel-rear.png", cx: 699.3, cy: 241.3, r: 59, tyreR: 76.5 },
    ],
  },
},
```

(The numbers above are only an example; use the ones the script prints.)
