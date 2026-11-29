"""Turns an illustrated scene (a "plate") into an animated 1080x1920 background video.

  python tools/make_plate_bg.py plate.png out.mp4 --frames 1500 --particles petals --glow 80,344 999,344

Motion: a slow push-in, drifting particles, and flickering glows on painted lanterns/candles.
particles: petals (rose), bluepetals (blue and white), marigold, sparkles (gold), fairy (warm twinkling lights), none
"""
import argparse, math, os, subprocess
import numpy as np, cv2

W, H = 1080, 1920
ap = argparse.ArgumentParser()
ap.add_argument('plate'); ap.add_argument('out')
ap.add_argument('--frames', type=int, default=1500)
ap.add_argument('--particles', default='petals')
ap.add_argument('--glow', nargs='*', default=[], help='x,y points (1080x1920 coords) that flicker like lantern light')
ap.add_argument('--zoom', type=float, default=0.06, help='total push-in over the video (0.06 = 6%%)')
ap.add_argument('--focus', default='540,960', help='x,y the camera pushes towards')
ap.add_argument('--test', default='', help='comma list of frames to save as PNG instead of encoding')
a = ap.parse_args()
rng = np.random.default_rng(7)

src = cv2.imread(a.plate, cv2.IMREAD_UNCHANGED)
if src.shape[2] == 4:
    src = src[..., :3]
# upscale to the output size (Lanczos) with a light sharpen, so 720p art holds up at 1080p
src = cv2.resize(src, (W, H), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
blur = cv2.GaussianBlur(src, (0, 0), 1.2)
src = np.clip(src * 1.35 - blur * 0.35, 0, 255)
fx, fy = (float(v) for v in a.focus.split(','))
glows = [tuple(float(v) for v in g.split(',')) for g in a.glow]

P = {'petals': 40, 'bluepetals': 40, 'marigold': 46, 'sparkles': 110, 'fairy': 90, 'none': 0}[a.particles]
px, py = rng.uniform(0, W, P), rng.uniform(-H, H, P)
pv, pph = rng.uniform(0.9, 2.2, P), rng.uniform(0, 6.28, P)
psz = rng.uniform(0.7, 1.3, P)
cols = {'petals': [(150, 150, 236), (196, 200, 248), (110, 90, 214), (232, 236, 250)],  # BGR
        'bluepetals': [(150, 90, 40), (235, 200, 150), (250, 250, 250), (210, 160, 90)],
        'marigold': [(30, 150, 250), (40, 200, 255), (24, 120, 240), (220, 236, 250)]}.get(a.particles)

tmp = a.out[:-4] + '.part.mp4'
proc = None
if not a.test:
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                             '-r', '30000/1001', '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
                             '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
tests = {int(v) for v in a.test.split(',') if v}
for f in range(a.frames):
    z = 1.0 + a.zoom * (f / max(1, a.frames - 1))
    M = np.float32([[z, 0, fx - z * fx], [0, z, fy - z * fy]])
    img = cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    if glows:  # lantern light breathing
        g = np.zeros((H // 4, W // 4), np.float32)
        for k, (gx, gy) in enumerate(glows):
            gx, gy = fx + z * (gx - fx), fy + z * (gy - fy)
            b = 0.75 + 0.25 * math.sin(f * 0.13 + k * 1.9) + 0.08 * math.sin(f * 0.71 + k)
            cv2.circle(g, (int(gx / 4), int(gy / 4)), 9, b, -1)
        g = cv2.resize(cv2.GaussianBlur(g, (0, 0), 9), (W, H))[..., None]
        img += g * np.array([40, 110, 150])
    if a.particles in ('petals', 'bluepetals', 'marigold'):
        for i in range(P):
            y = (py[i] + pv[i] * f) % (H + 60) - 30
            x = (px[i] + 34 * math.sin(pph[i] + f * 0.025)) % W
            ang = (pph[i] * 57 + f * 2.2) % 180
            c = cols[i % len(cols)]
            cv2.ellipse(img, (int(x), int(y)), (int(11 * psz[i]), int(6 * psz[i])), ang, 0, 360, c, -1, cv2.LINE_AA)
            cv2.ellipse(img, (int(x), int(y)), (int(11 * psz[i]), int(6 * psz[i])), ang, 200, 330,
                        tuple(min(255, v + 25) for v in c), 2, cv2.LINE_AA)
    elif a.particles in ('sparkles', 'fairy'):
        g = np.zeros((H // 2, W // 2), np.float32)
        for i in range(P):
            y = (py[i] - (0.5 if a.particles == 'sparkles' else 0.15) * pv[i] * f) % H
            x = px[i] + 10 * math.sin(pph[i] + f * 0.01)
            b = max(0.0, math.sin(pph[i] + f * (0.06 if a.particles == 'sparkles' else 0.1)))
            cv2.circle(g, (int(x / 2), int(y / 2)), max(1, int(2.2 * psz[i])), b, -1, cv2.LINE_AA)
        g = cv2.resize(cv2.GaussianBlur(g, (0, 0), 1.8) * 1.8 + g * 0.6, (W, H))[..., None]
        img += g * (np.array([150, 215, 255]) if a.particles == 'sparkles' else np.array([140, 200, 255]))
    k = min(1.0, f / 12.0, (a.frames - 1 - f) / 18.0)
    out = np.clip(img * max(0.0, k), 0, 255).astype(np.uint8)
    if a.test:
        if f in tests:
            cv2.imwrite(f'{a.out[:-4]}_f{f}.png', out)
        if f >= max(tests):
            break
        continue
    proc.stdin.write(out.tobytes())
    if f % 300 == 0:
        print(os.path.basename(a.out), 'frame', f, flush=True)
if proc:
    proc.stdin.close(); proc.wait()
    os.replace(tmp, a.out)
    print('done', a.out)
