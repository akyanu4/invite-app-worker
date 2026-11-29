"""Splits a painting with flower corners into a plain background and the flower clusters as cut-outs, so the
flowers can pop up on every card.

    python tools/make_flower_pop.py painting.png plate_out.png cutout_prefix
writes plate_out.png and <prefix>_<n>.png, and prints each cut-out's slot (centre, height, corner it grows from)
for a 1080x1920 card.
"""
import json, sys
import numpy as np, cv2
from scipy import ndimage

src, plate_out, prefix = sys.argv[1:4]
img = cv2.imread(src)[..., :3]
h, w = img.shape[:2]
g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1].astype(np.float32)
diff = np.abs(img.astype(np.float32) - cv2.GaussianBlur(img.astype(np.float32), (0, 0), 25)).sum(2)
ed = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
m = ((diff > 38) | (sat > 70) | (ed > 60)).astype(np.uint8)
m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
m = ndimage.binary_fill_holes(m).astype(np.uint8)
lab, n = ndimage.label(m)
sizes = ndimage.sum(m, lab, range(1, n + 1))
big = [i + 1 for i, s in enumerate(sizes) if s > h * w * 0.004]
keep = cv2.dilate(np.isin(lab, big).astype(np.uint8), np.ones((7, 7), np.uint8))
plate = cv2.inpaint(img, cv2.dilate(keep, np.ones((15, 15), np.uint8)), 25, cv2.INPAINT_TELEA)
cv2.imwrite(plate_out, cv2.GaussianBlur(plate, (0, 0), 1))
sx, sy = 1080 / w, 1920 / h
slots = []
for k, lb in enumerate(big):
    part = cv2.dilate((lab == lb).astype(np.uint8), np.ones((7, 7), np.uint8))
    a = cv2.GaussianBlur(part.astype(np.float32), (0, 0), 4) * cv2.dilate(part, np.ones((9, 9), np.uint8))
    ys, xs = np.nonzero(part)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([img, (a * 255).astype(np.uint8)])[y0:y1, x0:x1]
    path = f"{prefix}_{k}.png"
    cv2.imwrite(path, rgba)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # it grows from the corner of the card it sits in
    ax = 0.0 if cx < w / 2 else 1.0
    ay = 0.0 if cy < h / 2 else 1.0
    slots.append({"file": path.split("/")[-1], "x": round(cx * sx), "y": round(cy * sy),
                  "size": round((y1 - y0) * sy), "pop": [ax, ay]})
print(json.dumps(slots))
