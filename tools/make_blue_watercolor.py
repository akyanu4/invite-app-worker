"""Turns a cream painting with pink roses into the blue watercolour look (pale blue washes, navy and sky-blue
roses, white flowers, green leaves kept):

    python tools/make_blue_watercolor.py in.png out.png
"""
import sys
import numpy as np, cv2

src, out = sys.argv[1], sys.argv[2]
img = cv2.imread(src)[..., :3]
h, w = img.shape[:2]
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
# roses: pink and red (OpenCV hue 150..180 and 0..12), coloured enough
pink = (((H >= 145) | (H <= 14)) & (S > 35)).astype(np.float32)
pink = cv2.GaussianBlur(pink, (0, 0), 1.0)
deep = np.clip((S - 35) / 120, 0, 1)                     # deeper pinks -> navy, light pinks -> sky blue
newH = np.full_like(H, 108.0)
newS = np.clip(S * 1.25 + 40, 0, 255)
newV = V * (1 - 0.45 * deep)
# gold and cream (hue 15..35, low saturation) -> silvery blue-grey, so the page turns cool
cream = ((H > 12) & (H < 29)).astype(np.float32)  # gold and cream; leaves (hue 30+) stay green
cream = cv2.GaussianBlur(cream, (0, 0), 1.0) * (1 - pink)
H2 = H * (1 - pink) + newH * pink
S2 = S * (1 - pink) + newS * pink
V2 = V * (1 - pink) + newV * pink
H2 = H2 * (1 - cream) + 104 * cream
S2 = S2 * (1 - cream) + (S * 0.3) * cream
V2 = V2 * (1 - cream * 0.08)
leaf = ((H >= 29) & (H < 75) & (S > 25)).astype(np.float32) * (1 - pink)
S2 = S2 * (1 + 0.35 * leaf)
res = cv2.cvtColor(np.dstack([H2, S2, V2]).clip(0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
# soft blue watercolour clouds over the open paper
rng = np.random.default_rng(7)
n = np.zeros((h, w), np.float32)
for sc, wt in ((180, 0.6), (70, 0.3), (25, 0.1)):
    small = rng.random((h // sc + 2, w // sc + 2)).astype(np.float32)
    n += cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC) * wt
n = cv2.GaussianBlur(n, (0, 0), 6)
n = (n - n.min()) / (n.max() - n.min() + 1e-6)
paper = ((V > 200) & (S < 60)).astype(np.float32)
paper = cv2.GaussianBlur(paper, (0, 0), 8)
wash = np.array([235, 214, 180], np.float32)              # BGR pale sky blue
k = (paper * np.clip(n * 1.3 - 0.2, 0, 1) * 0.45)[..., None]
res = res * (1 - k) + wash * k
cv2.imwrite(out, res.clip(0, 255).astype(np.uint8))
