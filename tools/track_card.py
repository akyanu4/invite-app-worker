"""Follow the face of an invitation card through a Flow clip, frame by frame.

For a clip (720x1280, 24 fps) and a polygon around the card face on its first frame, finds the perspective
(homography) that carries the first frame's picture onto every later frame, smooths it, and resamples it to the
worker's 30000/1001 fps at 1080x1920. Writes the forward and reversed backgrounds and one track.json per background:

    {"fps": "30000/1001", "w": 1080, "h": 1920, "H": [[9 numbers per frame, row by row], ...]}

H[k] carries a point of the canonical frame (this clip's first frame, forward) to its place in frame k.

    python tools/track_card.py <prefix> <out dir> <clip.mp4> x1,y1,x2,y2,... [preview.png]
(the polygon is in 1080x1920 pixels of the first frame)
"""
import json, os, subprocess, sys
from pathlib import Path

import cv2
import numpy as np

prefix, out_root, clip, poly_arg = sys.argv[1:5]
preview = sys.argv[5] if len(sys.argv) > 5 else None
out_root = Path(out_root)
S = 1080 / 720
poly = np.array([float(v) for v in poly_arg.split(',')], np.float32).reshape(-1, 2)

cap = cv2.VideoCapture(clip)
frames = []
while True:
    ok, f = cap.read()
    if not ok:
        break
    frames.append(f)
n = len(frames)
fps_src = 24.0
gray = [cv2.createCLAHE(2.0, (8, 8)).apply(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)) for f in frames]
poly_src = poly / S  # polygon in the 720x1280 frames

sift = cv2.SIFT_create(nfeatures=4000)
REF = int(os.environ.get('REF', 0))  # the frame the polygon is drawn on (frames before it are not tracked)
m0 = np.zeros(gray[0].shape, np.uint8)
cv2.fillPoly(m0, [poly_src.astype(np.int32)], 255)
k0, d0 = sift.detectAndCompute(gray[REF], m0)
bf = cv2.BFMatcher()
H = [np.eye(3)] * (REF + 1)
for t in range(REF + 1, n):
    pred = cv2.perspectiveTransform(poly_src.reshape(-1, 1, 2), H[-1]).reshape(-1, 2)
    m = np.zeros(gray[t].shape, np.uint8)
    cv2.fillPoly(m, [pred.astype(np.int32)], 255)
    m = cv2.dilate(m, np.ones((41, 41), np.uint8))
    kt, dt = sift.detectAndCompute(gray[t], m)
    Hn = None
    if dt is not None and len(kt) > 12:
        good = [a for a, b in (p for p in bf.knnMatch(dt, d0, k=2) if len(p) == 2) if a.distance < 0.75 * b.distance]
        if len(good) >= 12:
            src = np.float32([k0[g.trainIdx].pt for g in good]).reshape(-1, 1, 2)
            dst = np.float32([kt[g.queryIdx].pt for g in good]).reshape(-1, 1, 2)
            Hn, inl = cv2.findHomography(src, dst, cv2.RANSAC, 2.5)
            if Hn is not None and int(inl.sum()) < 12:
                Hn = None
            else:
                print(t, 'inliers', int(inl.sum()), '/', len(good))
    if Hn is None:
        Hn = H[-1]
        print(t, 'no match: kept the last')
    H.append(Hn)

# smooth through the card's four corners (a rectangle spread over the face): moving average, then back to a homography
x0, y0, x1, y1 = poly_src[:, 0].min(), poly_src[:, 1].min(), poly_src[:, 0].max(), poly_src[:, 1].max()
rect = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
corners = np.array([cv2.perspectiveTransform(rect.reshape(-1, 1, 2), h).reshape(-1, 2) for h in H])  # n x 4 x 2
sm = corners.copy()
w = 4
for t in range(n):
    a, b = max(0, t - w), min(n, t + w + 1)
    sm[t] = corners[a:b].mean(axis=0)
Hs = [cv2.getPerspectiveTransform(rect, c.astype(np.float32)) for c in sm]
Hs = [np.diag([S, S, 1]) @ h @ np.diag([1 / S, 1 / S, 1]) for h in Hs]  # to 1080x1920 pixels

# resample to 30000/1001 fps by interpolating the corners
fps_out = 30000 / 1001
nout = int(round((n / fps_src) * fps_out))
rect1 = rect * S
cs = np.array([cv2.perspectiveTransform(rect1.reshape(-1, 1, 2), h).reshape(-1, 2) for h in Hs])
out = []
for k in range(nout):
    pos = min(k / fps_out * fps_src, n - 1)
    a = int(pos)
    b = min(a + 1, n - 1)
    c = cs[a] + (cs[b] - cs[a]) * (pos - a)
    out.append(cv2.getPerspectiveTransform(rect1, c.astype(np.float32)))


def write(name, rev):
    d = out_root / f'{prefix}_{name}'
    d.mkdir(parents=True, exist_ok=True)
    src = clip
    vf = ('reverse,' if rev else '') + 'fps=24,scale=1080:1920:flags=lanczos,unsharp=5:5:0.5,fps=30000/1001,format=yuv420p'
    tmp = d / 'bg.tmp.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vf', vf, '-an', '-c:v', 'libx264', '-crf', '22',
                    '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', str(tmp)], check=True)
    tmp.rename(d / 'background.mp4')
    m = len(out)
    hs = out[::-1] if rev else out
    (d / 'track.json').write_text(json.dumps({'fps': '30000/1001', 'w': 1080, 'h': 1920, 'frames': m,
                                              'H': [[round(float(v), 6) for v in h.flatten()] for h in hs]}))
    print('wrote', d, m, 'frames')


write('f', False)
write('r', True)

if preview:  # the card's polygon drawn on frames at 0, 2, 4, 6 and 7.9 s of the forward clip
    tiles = []
    for sec in (0, 2, 4, 6, 7.9):
        k = min(int(sec * fps_out), len(out) - 1)
        cap = cv2.VideoCapture(str(out_root / f'{prefix}_f' / 'background.mp4'))
        cap.set(cv2.CAP_PROP_POS_FRAMES, k)
        ok, fr = cap.read()
        p = cv2.perspectiveTransform((poly).reshape(-1, 1, 2), out[k]).reshape(-1, 2).astype(np.int32)
        cv2.polylines(fr, [p], True, (0, 255, 255), 4)
        tiles.append(cv2.resize(fr, (270, 480)))
    cv2.imwrite(preview, np.hstack(tiles))
