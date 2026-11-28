"""Animated background from two illustrations: closed doors (cut-out) that open, then the camera moves
through the doorway into the scene behind (a plate), where petals drift.

  python tools/make_doors_bg.py doors_closed.png doors_inside.png out.mp4 [--frames 1500] [--test 20,90,170,400]

Timeline (frames at 29.97 fps): closed 0-30, doors open 30-120, move through 120-210, then the inside.
"""
import argparse, math, os, subprocess
import numpy as np, cv2

W, H = 1080, 1920
ap = argparse.ArgumentParser()
ap.add_argument('doors'); ap.add_argument('inside'); ap.add_argument('out')
ap.add_argument('--frames', type=int, default=1500)
ap.add_argument('--test', default='')
a = ap.parse_args()
rng = np.random.default_rng(3)
WALL = np.array([226, 236, 246], np.float32)  # BGR ivory wall around the frame


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


inside = cv2.resize(cv2.imread(a.inside)[..., :3], (W, H), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
d = cv2.imread(a.doors, cv2.IMREAD_UNCHANGED)
d = cv2.resize(d, (W, H), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
bgr, alpha = d[..., :3], d[..., 3] / 255

# door leaves = the golden area inside the doorway (frame is ivory marble)
b, g, r = bgr[..., 0], bgr[..., 1], bgr[..., 2]
gold = ((r - b) > 45) & (r > 120) & (alpha > 0.5)
ys, xs = np.nonzero(gold)
# keep the big central blob only (the frame's thin gold trim is excluded by the opening)
m = cv2.morphologyEx(gold.astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
areas = stats[1:, cv2.CC_STAT_AREA]
keep = [1 + i for i, ar in enumerate(areas) if ar > 0.25 * areas.max()]  # both leaves
leaf = np.isin(lab, keep).astype(np.uint8)
leaf = cv2.morphologyEx(leaf, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
cnts, _ = cv2.findContours(leaf, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
leaf = np.zeros_like(leaf)
cv2.drawContours(leaf, cnts, -1, 1, -1)  # filled
x0, y0, lw, lh = cv2.boundingRect(leaf)
mid = x0 + lw // 2
leaf_f = leaf.astype(np.float32)
# frame layer: the cut-out with the doorway removed, wall colour outside it
frame_a = np.clip(alpha - leaf_f, 0, 1)
frame_rgb = bgr * frame_a[..., None] + WALL * (1 - frame_a[..., None])
frame_alpha = np.maximum(frame_a, (alpha < 0.5).astype(np.float32))  # outside the cut-out = wall (opaque)
frame_alpha[leaf > 0] = 0
leaves = [(bgr[y0:y0 + lh, x0:mid], leaf_f[y0:y0 + lh, x0:mid]), (bgr[y0:y0 + lh, mid:x0 + lw], leaf_f[y0:y0 + lh, mid:x0 + lw])]
cx, cy = x0 + lw / 2, y0 + lh * 0.55  # camera moves towards the doorway's centre

P = 36
px, py = rng.uniform(0, W, P), rng.uniform(-H, H, P)
pv, pph = rng.uniform(0.9, 2.0, P), rng.uniform(0, 6.28, P)
pc = [(150, 150, 236), (196, 200, 248), (110, 90, 214), (232, 236, 250)]

tmp = a.out[:-4] + '.part.mp4'
tests = {int(v) for v in a.test.split(',') if v}
proc = None if tests else subprocess.Popen(
    ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '30000/1001', '-i', '-',
     '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
for f in range(a.frames):
    op = smooth((f - 30) / 90)          # doors opening
    mv = smooth((f - 120) / 90)         # moving through
    # the inside: starts a little zoomed (seen far away), settles, then a very slow push
    zi = 1.12 - 0.12 * mv + 0.04 * max(0, f - 210) / max(1, a.frames - 210)
    Mi = np.float32([[zi, 0, W / 2 - zi * W / 2], [0, zi, H / 2 - zi * H / 2]])
    img = cv2.warpAffine(inside, Mi, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    if mv < 1:
        # compose doors on a full-size layer, then scale that layer up around the doorway
        lay = frame_rgb.copy()
        la = frame_alpha.copy()
        for side, (lb, lm) in enumerate(leaves):
            wv = max(2, int(lb.shape[1] * (1 - 0.92 * op)))  # leaf turns on its hinge
            sb = cv2.resize(lb, (wv, lh)) * (1 - 0.4 * op)
            sm = cv2.resize(lm, (wv, lh))
            xs0 = x0 if side == 0 else x0 + lw - wv
            reg = (slice(y0, y0 + lh), slice(xs0, xs0 + wv))
            lay[reg] = sb * sm[..., None] + lay[reg] * (1 - sm[..., None])
            la[reg] = np.maximum(la[reg], sm)
        z = 1 + 2.4 * mv ** 1.6
        M = np.float32([[z, 0, cx - z * cx], [0, z, cy - z * cy]])
        lay = cv2.warpAffine(lay, M, (W, H), flags=cv2.INTER_LINEAR)
        la = cv2.warpAffine(la, M, (W, H), flags=cv2.INTER_LINEAR)[..., None] * (1 - smooth((mv - 0.75) / 0.25))
        img = img * (1 - la) + lay * la
    if op > 0.3:
        for i in range(P):
            y = (py[i] + pv[i] * f) % (H + 60) - 30
            x = (px[i] + 34 * math.sin(pph[i] + f * 0.025)) % W
            cv2.ellipse(img, (int(x), int(y)), (11, 6), (pph[i] * 57 + f * 2.2) % 180, 0, 360, pc[i % 4], -1, cv2.LINE_AA)
    k = min(1.0, f / 12.0, (a.frames - 1 - f) / 18.0)
    out = np.clip(img * k, 0, 255).astype(np.uint8)
    if tests:
        if f in tests:
            cv2.imwrite(f'{a.out[:-4]}_f{f}.png', out)
        if f >= max(tests):
            break
        continue
    proc.stdin.write(out.tobytes())
    if f % 300 == 0:
        print(os.path.basename(a.out), 'frame', f, flush=True)
if proc:
    proc.stdin.close(); proc.wait(); os.replace(tmp, a.out); print('done', a.out)
