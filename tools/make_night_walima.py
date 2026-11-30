"""Paints the Night Walima scene: a navy sky with stars and a crescent moon, swags of warm string lights, and a
lit Mughal pavilion with lanterns and white flowers at the bottom. The top half stays calm for the words.

    python tools/make_night_walima.py worker/art/illustration_sources/night_walima.png
"""
import math, sys
import numpy as np, cv2

W, H = 1080, 1920
rng = np.random.default_rng(21)
out = sys.argv[1] if len(sys.argv) > 1 else 'night_walima.png'
ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)

# sky: deep navy at the top, a little lighter and warmer near the horizon
top, low = np.array([46, 16, 8], np.float32), np.array([96, 50, 26], np.float32)  # BGR
k = np.clip(ys / 1500, 0, 1)[..., None]
img = top * (1 - k) + low * k
haze = np.exp(-((ys - 1420) / 260) ** 2)[..., None] * np.array([40, 60, 90], np.float32)  # warm light from below
img += haze
# soft painterly texture
n = cv2.resize(cv2.GaussianBlur(rng.normal(0, 1, (H // 8, W // 8)).astype(np.float32), (0, 0), 2), (W, H))
img += n[..., None] * 5

glow = np.zeros((H, W), np.float32)
warm = np.zeros((H, W, 3), np.float32)


def dot(layer, x, y, r, v=1.0):
    cv2.circle(layer, (int(x), int(y)), max(1, int(r)), v, -1, cv2.LINE_AA)


# stars (few, small, mostly away from the middle)
for _ in range(260):
    x, y = rng.uniform(0, W), rng.uniform(0, 1150)
    r = rng.choice([1, 1, 1, 2])
    b = rng.uniform(0.35, 1.0)
    cv2.circle(img, (int(x), int(y)), r, tuple(float(v) for v in np.array([235, 235, 250]) * b), -1, cv2.LINE_AA)
# crescent moon, top right
mx, my, mr = 860, 230, 62
moon = np.zeros((H, W), np.float32)
dot(moon, mx, my, mr)
cut = np.zeros((H, W), np.float32)
dot(cut, mx + 26, my - 16, mr - 4)
moon = np.clip(moon - cut, 0, 1)
moon = cv2.GaussianBlur(moon, (0, 0), 1.2)
mg = cv2.GaussianBlur(moon, (0, 0), 40) * 1.6
img = img * (1 - mg[..., None] * 0.35) + np.array([200, 236, 255], np.float32) * mg[..., None] * 0.35
img = img * (1 - moon[..., None]) + np.array([200, 238, 255], np.float32) * moon[..., None]

# pavilion silhouette (navy, darker than the sky) with a gold outline and a warm lit arch
sil = np.zeros((H, W), np.uint8)
base_y = 1500
cv2.rectangle(sil, (150, base_y - 260), (930, 1920), 255, -1)           # the hall
cv2.ellipse(sil, (540, base_y - 260), (210, 200), 0, 180, 360, 255, -1)  # the dome
cv2.rectangle(sil, (530, base_y - 520), (550, base_y - 455), 255, -1)    # finial
dot(sil, 540, base_y - 528, 12, 255)
for cx in (210, 870):  # small domed kiosks at the corners
    cv2.rectangle(sil, (cx - 60, base_y - 330), (cx + 60, 1920), 255, -1)
    cv2.ellipse(sil, (cx, base_y - 330), (62, 60), 0, 180, 360, 255, -1)
    cv2.rectangle(sil, (cx - 4, base_y - 420), (cx + 4, base_y - 385), 255, -1)
s = sil.astype(np.float32) / 255
img = img * (1 - s[..., None]) + np.array([40, 14, 8], np.float32) * s[..., None]
edge = cv2.morphologyEx(sil, cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8)).astype(np.float32) / 255
gold = np.array([92, 170, 212], np.float32)
img = img * (1 - edge[..., None] * 0.85) + gold * edge[..., None] * 0.85

# arches: a big lit one in the middle, smaller ones either side
arch = np.zeros((H, W), np.uint8)


def arch_shape(m, cx, top_y, w, bottom):
    cv2.rectangle(m, (cx - w // 2, top_y + w // 2), (cx + w // 2, bottom), 255, -1)
    cv2.ellipse(m, (cx, top_y + w // 2), (w // 2, w // 2), 0, 180, 360, 255, -1)


arch_shape(arch, 540, base_y - 190, 220, 1920)
for cx in (300, 780):
    arch_shape(arch, cx, base_y - 100, 110, 1920)
a = cv2.GaussianBlur(arch.astype(np.float32) / 255, (0, 0), 2)
inner = np.array([70, 140, 214], np.float32) * (0.7 + 0.3 * np.clip((ys - (base_y - 200)) / 500, 0, 1))[..., None]
img = img * (1 - a[..., None]) + inner * a[..., None]
ae = cv2.morphologyEx(arch, cv2.MORPH_GRADIENT, np.ones((7, 7), np.uint8)).astype(np.float32) / 255
img = img * (1 - ae[..., None]) + gold * ae[..., None]
glow += cv2.GaussianBlur(a, (0, 0), 60) * 0.5

# string lights: catenary swags from the kiosks to the dome and across the sky
def swag(x0, y0, x1, y1, sag, n):
    pts = []
    for i in range(n + 1):
        u = i / n
        x = x0 + (x1 - x0) * u
        y = y0 + (y1 - y0) * u + sag * 4 * u * (1 - u)
        pts.append((x, y))
    cv2.polylines(img, [np.array(pts, np.int32)], False, (40, 40, 50), 2, cv2.LINE_AA)
    for x, y in pts[1:-1]:
        dot(glow, x, y, 6, 1.0)
        cv2.circle(img, (int(x), int(y)), 5, (170, 236, 255), -1, cv2.LINE_AA)


swag(0, 1080, 540, base_y - 470, 90, 18)
swag(540, base_y - 470, 1080, 1080, 90, 18)
swag(0, 1210, 210, base_y - 400, 40, 7)
swag(870, base_y - 400, 1080, 1210, 40, 7)
swag(-40, 1300, 1120, 1300, 120, 34)

# hanging lanterns in the side arches
for cx in (300, 780):
    y = base_y - 10
    cv2.line(img, (cx, base_y - 100 + 55), (cx, y - 30), (60, 110, 140), 2, cv2.LINE_AA)
    cv2.ellipse(img, (cx, y), (20, 30), 0, 0, 360, (110, 200, 250), -1, cv2.LINE_AA)
    dot(glow, cx, y, 26, 1.0)

# white flowers and leaves at the bottom corners
for cx, cy in ((80, 1840), (1000, 1840), (60, 1700), (1020, 1700), (200, 1900), (880, 1900)):
    for _ in range(14):
        x, y = cx + rng.normal(0, 60), cy + rng.normal(0, 45)
        ang = rng.uniform(0, 180)
        cv2.ellipse(img, (int(x), int(y)), (26, 10), ang, 0, 360, (60, 96, 52), -1, cv2.LINE_AA)
    for _ in range(9):
        x, y, r = cx + rng.normal(0, 55), cy + rng.normal(0, 40), rng.uniform(16, 26)
        cv2.circle(img, (int(x), int(y)), int(r), (222, 236, 244), -1, cv2.LINE_AA)
        cv2.circle(img, (int(x), int(y)), int(r * 0.45), (190, 214, 232), -1, cv2.LINE_AA)

# floor reflection of the warm light
fl = np.clip((ys - 1760) / 160, 0, 1) * radial if False else np.clip((ys - 1760) / 160, 0, 1)
img += (fl * np.exp(-((xs - 540) / 300) ** 2))[..., None] * np.array([30, 70, 110], np.float32)

# warm glow around every light
g = cv2.GaussianBlur(glow, (0, 0), 18) * 0.8 + cv2.GaussianBlur(glow, (0, 0), 50) * 0.5
img = img + g[..., None] * np.array([60, 150, 230], np.float32)
img = cv2.GaussianBlur(img, (0, 0), 0.6)
cv2.imwrite(out, np.clip(img, 0, 255).astype(np.uint8))
print('wrote', out)
