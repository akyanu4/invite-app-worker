"""A card we turn ourselves: a jewelled cover (back) and a blank inner page (front) drawn in 3D over a dark plum bokeh
table, flipping from the cover to the page three different ways. Because the card is ours, the page's position in every
frame is exact (track.json = homography of the rest position of the page onto its place in the frame), so words
written on it bend and turn with it perfectly.

    python tools/make_virtual_card.py <out dir> <kling opening clip.mp4>

Textures: the cover is the left velvet door of the first frame of the Kling "card opening" clip (mirrored to make a pair),
the page is the blank inner page of that clip at 4.6 s.
Timeline (30000/1001 fps): three cycles of 315 frames (10.5 s): cover for 12 frames, flip to the page over 72 frames, then
the page held with a slow drift and push-in. Cycle 0 flips about the vertical axis (right to left), cycle 1 about the horizontal
axis (top to bottom), cycle 2 about the vertical axis the other way with a rise of the camera.
"""
import json, subprocess, sys
from pathlib import Path

import cv2
import numpy as np

out_dir = Path(sys.argv[1])
clip = sys.argv[2]
W, H = 1080, 1920
FPS = 30000 / 1001
CYC, T_COVER, T_FLIP = 315, 12, 72
NC = 3
CX, CY = 540, 1010
HW, HH = 350, 468  # half width and height of the card at rest
D = 2600.0


def grab(t):
    cap = cv2.VideoCapture(clip)
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    assert ok
    return f


f0 = grab(0.05)
left = f0[300:1120, 78:384]
cover = np.hstack([left, np.full((820, 8, 3), (20, 8, 24), np.uint8), left[:, ::-1]])
cover = cv2.resize(cover, (2 * HW, 2 * HH), interpolation=cv2.INTER_CUBIC)
f1 = grab(4.6)
page = cv2.resize(f1[298:1188, 32:690], (2 * HW, 2 * HH), interpolation=cv2.INTER_CUBIC)
# soften the page's light fall-off a little so the words sit on an even paper
page = cv2.addWeighted(page, 0.85, cv2.GaussianBlur(page, (0, 0), 60), 0.15, 0)
tw, th = 2 * HW, 2 * HH
TEX_RECT = np.float32([[0, 0], [tw, 0], [tw, th], [0, th]])


def make_plate():
    rng = np.random.RandomState(7)
    y = np.linspace(0, 1, H)[:, None, None]
    base = (np.array([34, 14, 30]) * (1 - y) + np.array([52, 20, 46]) * y).astype(np.float32)  # BGR plum
    plate = np.repeat(base, W, axis=1)
    lights = np.zeros((H, W, 3), np.float32)
    for _ in range(46):
        r = int(rng.choice([26, 40, 58, 80, 110]))
        x, yy = rng.randint(0, W), rng.randint(0, int(H * 0.72))
        col = [(60, 120, 230), (70, 150, 255), (90, 80, 200), (150, 140, 255)][rng.randint(4)]
        cv2.circle(lights, (x, yy), r, tuple(float(c) * rng.uniform(0.15, 0.5) for c in col), -1, cv2.LINE_AA)
    lights = cv2.GaussianBlur(lights, (0, 0), 7)
    # a candle-warm glow low behind the card and a darker velvet table below it
    gl = np.zeros((H, W, 3), np.float32)
    cv2.ellipse(gl, (CX, 900), (520, 650), 0, 0, 360, (40, 70, 120), -1)
    gl = cv2.GaussianBlur(gl, (0, 0), 160)
    plate = plate + lights + gl
    vig = np.zeros((H, W), np.float32)
    cv2.ellipse(vig, (W // 2, H // 2), (int(W * 0.75), int(H * 0.62)), 0, 0, 360, 1.0, -1)
    vig = cv2.GaussianBlur(vig, (0, 0), 220)
    plate = plate * (0.35 + 0.65 * vig[..., None])
    table = np.clip((np.arange(H) - 1250) / 400.0, 0, 1)[:, None, None]
    plate = plate * (1 - 0.45 * table)
    return np.clip(plate, 0, 255).astype(np.uint8)


plate = make_plate()


def ease(p):
    return p * p * (3 - 2 * p)


def pose(k):
    """yaw, pitch, lift (toward the camera, px), push (px), cam rise (px) of the card in frame k."""
    c, i = divmod(k, CYC)
    kind = c % 3
    if i < T_COVER:
        p = 0.0
    elif i < T_COVER + T_FLIP:
        p = (i - T_COVER) / T_FLIP
    else:
        p = 1.0
    e = ease(p)
    ang = np.pi * (1 - e)  # pi = cover toward the camera, 0 = page toward the camera
    lift = 260 * np.sin(np.pi * p)
    h = max(0, i - T_COVER - T_FLIP) / 230.0  # 0..1 over the hold
    yaw0 = pitch0 = 0.0
    if kind == 0:
        yaw0 = -ang
    elif kind == 1:
        pitch0 = ang
    else:
        yaw0 = ang
    drift_y = 0.11 * np.sin(h * 2.6) * min(1, h * 4) * (1 if kind != 1 else 0.7)
    drift_p = 0.05 * np.sin(h * 2.0 + 1.0) * min(1, h * 4)
    push = 170 * ease(min(1, h))
    rise = 0.0
    if kind == 2:
        rise = -60 * ease(min(1, h))
    return yaw0 + drift_y, pitch0 + drift_p, lift, push, rise, p


corners = np.float32([[-HW, -HH], [HW, -HH], [HW, HH], [-HW, HH]])


def project(yaw, pitch, lift, push, rise):
    P = []
    for X, Y in corners:
        x1 = X * np.cos(yaw)
        z1 = -X * np.sin(yaw)
        y2 = Y * np.cos(pitch) - z1 * np.sin(pitch)
        z2 = Y * np.sin(pitch) + z1 * np.cos(pitch)
        z2 = z2 - lift - push
        s = D / (D + z2)
        P.append([CX + x1 * s, CY + rise + y2 * s])
    return np.float32(P)


rest = project(0, 0, 0, 0, 0)  # canonical: the card at rest facing the camera


def frame(k):
    yaw, pitch, lift, push, rise, p = pose(k)
    q = project(yaw, pitch, lift, push, rise)
    img = plate.astype(np.float32)
    # slow drift of the bokeh behind
    M = np.float32([[1, 0, -0.25 * (k % 1000) % 60], [0, 1, 0]])
    img = cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    # shadow on the table, bigger and softer while the card is lifted
    sh = np.zeros((H, W), np.float32)
    sq = q.copy()
    sq[:, 1] = CY + 560 + (sq[:, 1] - CY) * 0.18 + lift * 0.25
    sq[:, 0] = CX + (sq[:, 0] - CX) * 1.04
    cv2.fillConvexPoly(sh, sq.astype(np.int32), 1.0, cv2.LINE_AA)
    sh = cv2.GaussianBlur(sh, (0, 0), 38 + lift * 0.08)
    img = img * (1 - 0.55 * sh[..., None] * (1.0 - 0.3 * lift / 260))
    # which face looks at the camera
    nz = np.cos(yaw) * np.cos(pitch)
    if nz >= 0:
        tex, src = page, TEX_RECT
    else:
        tex, src = cover, TEX_RECT[[1, 0, 3, 2]]  # seen from behind: mirrored
    Hm = cv2.getPerspectiveTransform(src, q)
    warped = cv2.warpPerspective(tex, Hm, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    mask = np.zeros((H, W), np.float32)
    cv2.fillConvexPoly(mask, q.astype(np.int32), 1.0, cv2.LINE_AA)
    mask = cv2.GaussianBlur(mask, (0, 0), 0.8)
    shade = 0.62 + 0.38 * abs(nz) ** 0.8
    gloss = 0.06 * np.sin(yaw * 2.2 + pitch * 3.0) + 0.0
    wf = np.clip(warped.astype(np.float32) * (shade + gloss), 0, 255)
    img = img * (1 - mask[..., None]) + wf * mask[..., None]
    # a fine light edge (the card's thickness)
    edge = np.zeros((H, W), np.float32)
    cv2.polylines(edge, [q.astype(np.int32)], True, 1.0, 3, cv2.LINE_AA)
    img = img + 40 * edge[..., None] * mask[..., None] * (1 - abs(nz) * 0.5)
    return np.clip(img, 0, 255).astype(np.uint8), cv2.getPerspectiveTransform(rest, q)


out_dir.mkdir(parents=True, exist_ok=True)
tmp = out_dir / 'bg.tmp.mp4'
proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r',
                         '30000/1001', '-i', '-', '-an', '-c:v', 'libx264', '-crf', '21', '-preset', 'veryfast', '-g', '30',
                         '-pix_fmt', 'yuv420p', str(tmp)], stdin=subprocess.PIPE)
Hs = []
n = CYC * NC
for k in range(n):
    im, h = frame(k)
    proc.stdin.write(im.tobytes())
    Hs.append([round(float(v), 6) for v in (h / h[2, 2]).flatten()])
    if k in (0, 40, 70, 100, 200, 315 + 40, 315 + 90, 630 + 40, 630 + 100):
        cv2.imwrite(f'/tmp/vc/f{k:04d}.png', cv2.resize(im, (270, 480)))
proc.stdin.close()
proc.wait()
tmp.rename(out_dir / 'background.mp4')
(out_dir / 'track.json').write_text(json.dumps({'fps': '30000/1001', 'w': W, 'h': H, 'frames': n, 'H': Hs}))
print('wrote', out_dir, n, 'frames')
