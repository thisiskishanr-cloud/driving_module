"""Cut a side-view car photo out of a plain studio background, and cut its wheels separately.

usage: python3 cutout.py SRC OUT_PREFIX fx,fy rx,ry r [body_bottom]
  SRC          side-on photo of the car on a plain, light background, nose pointing LEFT
  OUT_PREFIX   e.g. ../../frontend/public/vehicles/maruti-suzuki-dzire
  fx,fy rx,ry  rough centres of the front and rear wheel, in source-image pixels
  r            rough tyre radius in source pixels
  body_bottom  optional: source row just below the lowest body panel, if a floor shadow
               survives under the car

Writes OUT_PREFIX.png (car), OUT_PREFIX-wheel-front.png, OUT_PREFIX-wheel-rear.png,
and, in the current folder, <name>.json (the numbers for lib/vehiclePhotos.ts) and
<name>-preview.png (check it: top = car, bottom = wheels turned 50 degrees).
"""
import json
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

src, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
guess = [tuple(map(float, sys.argv[3].split(","))), tuple(map(float, sys.argv[4].split(",")))]
R0 = float(sys.argv[5])

img = Image.open(src).convert("RGB")
a = np.asarray(img).astype(np.float32)
H, W, _ = a.shape
mx, mn = a.max(axis=2), a.min(axis=2)
sat = (mx - mn) / np.maximum(mx, 1)

# 1. background colour from the top corners; flood-fill everything close to it from the border
corners = np.concatenate([a[:20, :20].reshape(-1, 3), a[:20, -20:].reshape(-1, 3)])
bgc = np.median(corners, axis=0)
dist = np.sqrt(((a - bgc) ** 2).sum(axis=2))
T = 18.0
bg = np.zeros((H, W), bool)
q = deque([(y, x) for x in range(W) for y in (0, H - 1)] + [(y, x) for y in range(H) for x in (0, W - 1)])
while q:
    y, x = q.popleft()
    if bg[y, x] or dist[y, x] > T:
        continue
    bg[y, x] = True
    if y > 0: q.append((y - 1, x))
    if y < H - 1: q.append((y + 1, x))
    if x > 0: q.append((y, x - 1))
    if x < W - 1: q.append((y, x + 1))

# 2. exact wheel centres: fit a circle to the outer edge of the silver rim (least squares),
#    then measure the tyre by walking outward from the rim edge through the dark rubber
from scipy import ndimage  # noqa: E402

def fit_circle(px, py):
    A = np.c_[2 * px, 2 * py, np.ones(len(px))]
    b = px ** 2 + py ** 2
    (cx, cy, c), *_ = np.linalg.lstsq(A, b, rcond=None)
    return cx, cy, float(np.sqrt(c + cx ** 2 + cy ** 2))

yy, xx = np.mgrid[0:H, 0:W]
wheels = []
for gx, gy in guess:
    near = (xx - gx) ** 2 + (yy - gy) ** 2 < (0.95 * R0) ** 2
    rim = near & (mn > 105) & (sat < 0.22)
    rim = ndimage.binary_closing(rim, iterations=2)
    rim = ndimage.binary_fill_holes(rim)
    lab, _ = ndimage.label(rim)
    l = lab[int(gy), int(gx)] or np.bincount(lab[near].ravel())[1:].argmax() + 1
    disc = lab == l
    edge = disc & ~ndimage.binary_erosion(disc)
    ey, ex = np.where(edge)
    cx, cy, rr = fit_circle(ex.astype(float), ey.astype(float))
    for _ in range(3):  # drop outliers (e.g. where the rim touches a bright floor) and refit
        d = np.abs(np.hypot(ex - cx, ey - cy) - rr)
        keep = d < max(1.5, 2.5 * np.median(d))
        cx, cy, rr = fit_circle(ex[keep].astype(float), ey[keep].astype(float))
    rs = []
    for ang in np.arange(190, 351, 8):  # lower half: tyre meets the light floor/background
        t = np.radians(ang)
        dark = 0
        for r in np.arange(rr + 1, rr * 1.8, 0.5):
            x = int(round(cx + r * np.cos(t))); y = int(round(cy - r * np.sin(t)))
            if not (0 <= x < W and 0 <= y < H):
                break
            if mn[y, x] < 85:
                dark += 1
            elif dark >= 4:
                rs.append(r); break
    tyre_r = float(np.median(rs)) if rs else rr * 1.3
    wheels.append((cx, cy, tyre_r, rr))

# 3. lowest body line: below it only the tyres are car (the rest is floor shadow / reflection)
inside_tyre = np.zeros((H, W), bool)
for cx, cy, r, _ in wheels:
    inside_tyre |= (xx - cx) ** 2 + (yy - cy) ** 2 <= (r + 0.5) ** 2
car_like = (~bg) & ((sat > 0.35) | (mn < 45)) & ~inside_tyre
rows = np.where(car_like.any(axis=1))[0]
body_bottom = int(rows.max()) + 1
if len(sys.argv) > 6:  # manual override: lowest body pixel row + 1 (source pixels)
    body_bottom = int(sys.argv[6])
alpha = np.where(bg, 0.0, 1.0)
alpha[body_bottom:, :] = np.where(inside_tyre[body_bottom:, :], 1.0, 0.0)
# tyres stop where they touch the floor
ground = int(max(cy + r for _, cy, r, _ in wheels))
alpha[ground:, :] = 0
# shadow pixels left above the body line but under the car (between tyres): unsaturated mid-grey
under = np.zeros((H, W), bool)
under[int(min(w[1] for w in wheels)):body_bottom, :] = True
alpha[under & ~inside_tyre & (sat < 0.12) & (mn > 60) & (dist < 70)] = 0

# 4. soft, colour-corrected edge
hard = alpha > 0.5
edge = (np.asarray(Image.fromarray((~hard * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0) & hard
alpha[edge] = np.clip(dist[edge] / 60.0, 0.35, 1)
rgb = a.copy()
m = (alpha > 0) & (alpha < 1)
for c in range(3):
    rgb[..., c][m] = np.clip((a[..., c][m] - (1 - alpha[m]) * bgc[c]) / alpha[m], 0, 255)
cut = Image.fromarray(np.dstack([rgb, alpha * 255]).astype(np.uint8), "RGBA")
bbox = cut.getbbox()
cut = cut.crop(bbox)
cut.save(f"{out}.png", optimize=True)
ox, oy = bbox[0], bbox[1]

# 5. wheels: circular crops centred on the hub (2x supersampled for a sub-pixel centre)
spec = []
for name, (cx, cy, tr, rr) in zip(("front", "rear"), wheels):
    # crop the rim plus part of the rubber; the outer tyre ring stays with the body image
    Rw = round(min(tr - 1.5, rr + 0.45 * (tr - rr)))
    S = 4
    big = cut.resize((cut.width * S, cut.height * S), Image.LANCZOS)
    lx, ly = cx - ox, cy - oy
    box = tuple(int(round(v * S)) for v in (lx - Rw, ly - Rw, lx + Rw, ly + Rw))
    w = big.crop(box)
    mask = Image.new("L", w.size, 0)
    ImageDraw.Draw(mask).ellipse((2, 2, w.width - 3, w.height - 3), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(3))
    w.putalpha(Image.fromarray(np.minimum(np.asarray(w.split()[3]), np.asarray(mask))))
    w = w.resize((4 * Rw, 4 * Rw), Image.LANCZOS)
    w.save(f"{out}-wheel-{name}.png", optimize=True)
    spec.append({"name": name, "cx": round(lx, 1), "cy": round(ly, 1), "r": Rw, "tyre_r": round(tr, 1), "rim_r": round(rr, 1)})

meta = {"width": cut.width, "height": cut.height, "body_bottom": body_bottom - oy, "wheels": spec}
print(json.dumps(meta))
json.dump(meta, open(f"{os.path.basename(out)}.json", "w"))

# previews: on the dashboard stage colour, plus a test with the wheels turned 50 degrees
prev = Image.new("RGBA", cut.size, (236, 236, 239, 255))
prev.alpha_composite(cut)
test = prev.copy()
for wsp in spec:
    wi = Image.open(f"{out}-wheel-{wsp['name']}.png").resize((2 * wsp["r"], 2 * wsp["r"]), Image.LANCZOS).rotate(-50, resample=Image.BICUBIC)
    test.alpha_composite(wi, (int(round(wsp["cx"] - wsp["r"])), int(round(wsp["cy"] - wsp["r"]))))
sheet = Image.new("RGB", (cut.width, cut.height * 2), "white")
sheet.paste(prev.convert("RGB"), (0, 0))
sheet.paste(test.convert("RGB"), (0, cut.height))
sheet.save(f"{os.path.basename(out)}-preview.png")
