"""Turns a painted scene into a hand-drawn pencil/ink sketch on warm paper, for the sketch stories.

    python tools/make_sketch.py in.png out.png [--tint 0.25]
--tint keeps a little of the painting's colour as a light wash (0 = pure pencil).
"""
import argparse
import numpy as np, cv2

ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--tint', type=float, default=0.22)
a = ap.parse_args()
raw = cv2.imread(a.src, cv2.IMREAD_UNCHANGED)
alpha = raw[..., 3] if raw.shape[2] == 4 else None  # cut-outs keep their transparency
img = raw[..., :3].astype(np.float32)
if alpha is not None:  # judge brightness and lines on white, not on the transparent black
    img = img * (alpha[..., None] / 255.0) + 255 * (1 - alpha[..., None] / 255.0)
h, w = img.shape[:2]
gray8 = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2GRAY)
# smooth paper and watercolour grain (night skies) but keep the drawn edges
dark = gray8.mean() < 120
if dark:  # a night painting: smooth the sky grain, lift it so it reads as pencil on paper, not a dark page
    for _ in range(2):
        gray8 = cv2.bilateralFilter(gray8, 9, 24, 7)
    gray8 = cv2.normalize(cv2.createCLAHE(2.0, (8, 8)).apply(gray8), None, 40, 255, cv2.NORM_MINMAX)
gray = gray8.astype(np.float32)
# colour dodge of the grey picture by its blurred negative = pencil lines
blur = cv2.GaussianBlur(255 - gray, (0, 0), 3 if dark else 6)
sketch = np.clip(gray * 255 / np.maximum(1, 255 - blur), 0, 255)
# darken and firm up the lines a little, keep soft shading
sketch = 255 - np.clip((255 - sketch) * (2.6 if dark else 1.6), 0, 255)
edges = cv2.Canny(cv2.GaussianBlur(gray8, (0, 0), 1.6), 50, 130).astype(np.float32)
edges = cv2.GaussianBlur(edges, (0, 0), 0.7)
sketch = np.clip(sketch - edges * 0.35, 0, 255)
# warm paper with grain
rng = np.random.default_rng(1)
grain = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 1.2) * 6
paper = np.array([228, 240, 248], np.float32) + grain[..., None]          # BGR, cream
ink = np.array([52, 60, 78], np.float32)                                   # BGR, sepia-brown graphite
t = (sketch / 255)[..., None]
out = paper * t + ink * (1 - t)
# a light watercolour wash of the original colours
wash = cv2.GaussianBlur(img, (0, 0), 3)
lum = cv2.cvtColor(wash.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)[..., None]
chroma = wash - lum
out = np.clip(out + chroma * a.tint, 0, 255)
out = out.astype(np.uint8)
if alpha is not None:
    out = np.dstack([out, alpha])
cv2.imwrite(a.out, out)
