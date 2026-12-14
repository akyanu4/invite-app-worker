"""Builds the looping 40 s background for the Sports Stadium birthday design from one still (generic player, no name).

    python tools/make_sports_background.py still.jpg [out.mp4]
Slow breathing push-in, pulsing floodlights, rising sparks, darker sky so light text reads. Loops seamlessly (40 s)."""
import math, subprocess, sys
from pathlib import Path
import cv2, numpy as np

W, H, FPS, DUR = 1080, 1920, 30000 / 1001, 40.0
src = cv2.imread(sys.argv[1])
out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / 'worker/templates/bd_sports/background.mp4')
out.parent.mkdir(parents=True, exist_ok=True)
big = cv2.resize(src, (int(W * 1.12), int(H * 1.12)), interpolation=cv2.INTER_AREA)
ys = np.linspace(0, 1, H, dtype=np.float32)
shade = (1 - 0.80 * np.clip(1 - ys / 0.70, 0, 1) ** 0.9)[:, None, None]       # darker sky behind the words
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
lights = [(0.13, 0.585), (0.87, 0.585)]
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
