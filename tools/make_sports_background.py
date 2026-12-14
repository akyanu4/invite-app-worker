"""Builds the looping 40 s background for the Sports Stadium birthday design (generic player, no name).

    python tools/make_sports_background.py clip.mp4 [out.mp4] [start end]   (a short video of the player dribbling: its settled
                                                                           part start..end is looped with a cross-fade)
    python tools/make_sports_background.py still.jpg [out.mp4]            (a still: slow push-in, floodlights, sparks)
Slow breathing push-in, pulsing floodlights, rising sparks, darker sky so light text reads. Loops seamlessly (40 s)."""
import math, subprocess, sys
from pathlib import Path
import cv2, numpy as np

W, H, FPS, DUR = 1080, 1920, 30000 / 1001, 40.0
IS_VIDEO = sys.argv[1].lower().endswith(('.mp4', '.mov', '.webm'))
src = None if IS_VIDEO else cv2.imread(sys.argv[1])
out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / 'worker/templates/bd_sports/background.mp4')
out.parent.mkdir(parents=True, exist_ok=True)
big = None if IS_VIDEO else cv2.resize(src, (int(W * 1.12), int(H * 1.12)), interpolation=cv2.INTER_AREA)
ys = np.linspace(0, 1, H, dtype=np.float32)
shade = (1 - 0.80 * np.clip(1 - ys / 0.62, 0, 1) ** 0.9)[:, None, None]       # darker sky behind the words
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
lights = [(0.13, 0.585), (0.87, 0.585)]

if IS_VIDEO:
    t0 = float(sys.argv[3]) if len(sys.argv) > 4 else 4.6
    t1 = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0
    cap = cv2.VideoCapture(sys.argv[1]); sfps = cap.get(cv2.CAP_PROP_FPS) or 24
    frames = []
    while True:
        ok, f = cap.read()
        if not ok: break
        frames.append(f)
    SC = 0.82
    seg = frames[int(t0 * sfps):int(t1 * sfps)]
    L = len(seg) / sfps; X = 0.5; P = L - X                                    # one cycle is P seconds; the last X seconds blend into the start
    def at(tt):
        return seg[min(len(seg) - 1, int(tt * sfps))]
    def grade(f):
        f = cv2.resize(f, (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
        return f * shade
    pr = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '30000/1001', '-i', '-',
                           '-c:v', 'libx264', '-crf', '22', '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    INTRO = len(sys.argv) > 5 and sys.argv[5] == 'intro'   # play the whole clip once, then loop its settled end part; wrap back to the start at the very end
    allf = frames; asf = lambda tt: allf[min(len(allf) - 1, int(tt * sfps))]
    for i in range(int(DUR * FPS)):
        t = i / FPS
        if INTRO:
            Ts = t1 - X                                    # moment the loop cycle takes over from real playback
            if t < Ts:
                fr = asf(t).astype(np.float32)
            else:
                tau = (t - Ts) % P
                w = tau / X if tau < X else 1.0
                fr = cv2.addWeighted(at(P + tau).astype(np.float32), 1 - w, at(tau).astype(np.float32), w, 0) if tau < X else at(tau).astype(np.float32)
            if t > DUR - 1.0:                              # blend back into the first frame so the 40 s loop has no jump
                wl = (t - (DUR - 1.0)) / 1.0
                fr = cv2.addWeighted(fr, 1 - wl, asf(t - (DUR - 1.0)).astype(np.float32), wl, 0)
        else:
            tau = (i / FPS) % P
            if tau < X:
                w = tau / X
                fr = cv2.addWeighted(at(P + tau).astype(np.float32), 1 - w, at(tau).astype(np.float32), w, 0)
            else:
                fr = at(tau).astype(np.float32)
        fr = cv2.resize(fr, (W, H), interpolation=cv2.INTER_CUBIC)
        fr = cv2.warpAffine(fr, np.float32([[SC, 0, W / 2 * (1 - SC)], [0, SC, H * (1 - SC)]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT) * shade
        pr.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    pr.stdin.close(); pr.wait()
    print('wrote', out, out.stat().st_size // 1024, 'KB'); sys.exit(0)
rng = np.random.default_rng(5)
N = 46
sx, sp, ph, sz = rng.random(N), 0.3 + rng.random(N) * 0.7, rng.random(N), 2 + rng.random(N) * 3
n = int(DUR * FPS)
p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '30000/1001', '-i', '-',
                      '-c:v', 'libx264', '-crf', '22', '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
for i in range(n):
    t = i / FPS; u = t / DUR
    s = 1.0 + 0.03 * (1 - math.cos(2 * math.pi * u * 2)) / 2                    # two slow breaths in 40 s
    ax, ay = 0.5 * W, 0.8 * H
    k = 1.12
    M = np.float32([[s / k, 0, ax - ax * s], [0, s / k, ay - ay * s]]) if False else None
    sc = s / 1.12 * 1.12 / 1.0
    M = np.float32([[s, 0, ax - ax * s - (big.shape[1] - W) / 2 * s], [0, s, ay - ay * s - (big.shape[0] - H) / 2 * s]])
    fr = cv2.warpAffine(big, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    fr *= shade
    for j, (lx, ly) in enumerate(lights):
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * (u * 8 + j * 0.37))
        d2 = ((xx - lx * W) ** 2 + (yy - ly * H) ** 2)
        g = np.exp(-d2 / (2 * (70 + 25 * pulse) ** 2)) * (0.18 + 0.14 * pulse)
        fr += g[..., None] * np.array([150, 215, 255], np.float32)
    sp_l = np.zeros((H, W, 3), np.uint8)
    for q in range(N):                                                           # sparks rise, loop every 40 s / round(sp*8)
        cyc = max(1, round(sp[q] * 8))
        v = (u * cyc + ph[q]) % 1.0
        x = (sx[q] + 0.02 * math.sin(2 * math.pi * (u * 3 + ph[q]))) % 1.0 * W
        y = (1.0 - v) * H
        a = math.sin(math.pi * v) * 0.8
        cv2.circle(sp_l, (int(x), int(y)), int(sz[q]), (int(110 * a), int(190 * a), int(255 * a)), -1, cv2.LINE_AA)
    fr += cv2.GaussianBlur(sp_l, (0, 0), 1.5).astype(np.float32) * 1.4
    p.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait()
print('wrote', out, out.stat().st_size // 1024, 'KB')
