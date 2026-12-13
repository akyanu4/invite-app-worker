"""Envelope Arch Story backgrounds.  A sealed envelope opens (a Kling clip, watermark cropped away), dissolves into a royal
palace arch (a Google Flow still, couple seated at the right) and the camera glides into the sunset opening of the arch,
where the words are written.  Petals drift and the lanterns twinkle.

    python tools/make_env_arch.py <kling_envelope.mp4> <arch.jpg> <out_dir>      # env_arch_open/ and env_arch_text/ backgrounds
"""
import math, subprocess, sys
from pathlib import Path
import cv2, numpy as np

W, H = 1080, 1920
FPS = 30000 / 1001
CX, CY_WIDE, CY_CLOSE = 730.0, 1288.0, 1480.0       # arch centre line, camera heights (image px)


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class Cam:
    def __init__(self, img):
        self.img = img
        self.base = W / img.shape[1]

    def frame(self, z, cx, cy):
        s = self.base * z
        M = np.float32([[s, 0, W / 2 - s * cx], [0, s, H / 2 - s * cy]])
        return cv2.warpAffine(self.img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), s, cx, cy


def star(n=33):
    y, x = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
    r = np.sqrt(x * x + y * y)
    g = np.exp(-(r / 6.0) ** 2)
    cross = np.exp(-(np.abs(x) / 1.6) ** 2) * np.exp(-(np.abs(y) / 15.0) ** 2) + np.exp(-(np.abs(y) / 1.6) ** 2) * np.exp(-(np.abs(x) / 15.0) ** 2)
    return np.clip(g * 0.9 + cross * 0.7, 0, 1)


STAR = star()
# lantern and chandelier lights, in image px
SPARK = [(620, 590), (830, 590), (480, 640), (970, 640), (360, 700), (1085, 700), (500, 760), (935, 780), (405, 835), (1045, 840),
         (435, 940), (1015, 940), (690, 800), (760, 830), (720, 700), (650, 740), (800, 740), (200, 2220), (260, 2330), (450, 2250),
         (520, 2350), (300, 2090)]


def sparkles(frame, t, s, cx, cy):
    for i, (x, y) in enumerate(SPARK):
        a = 0.5 + 0.5 * math.sin(2 * math.pi * (t / (2.6 + (i % 4) * 0.5)) + i * 1.7)
        a = a ** 2.2
        px, py = int(W / 2 + s * (x - cx)), int(H / 2 + s * (y - cy))
        n = STAR.shape[0] // 2
        if px < n or py < n or px >= W - n or py >= H - n:
            continue
        roi = frame[py - n:py + n + 1, px - n:px + n + 1].astype(np.float32)
        glow = (STAR * a * 0.85)[..., None] * np.float32([150, 205, 255])   # BGR warm gold
        frame[py - n:py + n + 1, px - n:px + n + 1] = np.clip(roi + glow, 0, 255).astype(np.uint8)


class Petals:
    def __init__(self, n=16, seed=4):
        r = np.random.RandomState(seed)
        self.p = [dict(x=r.uniform(0, W), y0=r.uniform(-400, H), v=r.uniform(46, 84), sw=r.uniform(18, 50), ph=r.uniform(0, 6.3),
                       f=r.uniform(0.25, 0.55), sz=r.uniform(9, 17), rot=r.uniform(0, 6.3), rv=r.uniform(-1.4, 1.4),
                       col=[(200, 170, 245), (215, 200, 250), (190, 190, 255)][i % 3]) for i in range(n)]

    def draw(self, frame, t):
        ov = np.zeros((H // 2, W // 2, 3), np.uint8)
        m = np.zeros((H // 2, W // 2), np.uint8)
        for q in self.p:
            y = (q['y0'] + q['v'] * t) % (H + 600) - 300
            x = q['x'] + q['sw'] * math.sin(2 * math.pi * q['f'] * t + q['ph'])
            a = (q['rot'] + q['rv'] * t) * 57.3
            c = (int(x / 2), int(y / 2))
            ax = (max(2, int(q['sz'] / 2)), max(1, int(q['sz'] / 2 * (0.45 + 0.4 * abs(math.sin(q['rot'] + q['rv'] * t * 1.3))))))
            cv2.ellipse(ov, c, ax, a, 0, 360, q['col'], -1, cv2.LINE_AA)
            cv2.ellipse(m, c, ax, a, 0, 360, 190, -1, cv2.LINE_AA)
        ov = cv2.resize(ov, (W, H), interpolation=cv2.INTER_LINEAR)
        m = cv2.GaussianBlur(cv2.resize(m, (W, H)), (0, 0), 1.2).astype(np.float32)[..., None] / 255
        frame[:] = np.clip(frame * (1 - m) + ov * m, 0, 255).astype(np.uint8)


def writer(path):
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '30000/1001', '-i', '-',
                             '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '24', '-maxrate', '3500k', '-bufsize', '7000k',
                             '-pix_fmt', 'yuv420p', '-r', '30000/1001', str(path) + '.tmp.mp4'], stdin=subprocess.PIPE)


def close(p, path):
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit('ffmpeg failed')
    Path(str(path) + '.tmp.mp4').rename(path)


def envelope_frames(clip, upto):
    # crop away the watermarks, bring it to 1080x1920 at the same frame rate
    cmd = ['ffmpeg', '-v', 'error', '-i', clip, '-t', str(upto), '-vf', 'crop=600:1067:60:70,scale=1080:1920:flags=lanczos,fps=30000/1001',
           '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (W * H * 3)
    return [np.frombuffer(raw, np.uint8, W * H * 3, i * W * H * 3).reshape(H, W, 3).copy() for i in range(n)]


def path_open(u):
    """wide view, then glide into the arch opening"""
    if u < 2.2:
        k = ease(u / 2.2)
        return 1.0 + 0.05 * k, CX, CY_WIDE + 8 * k
    k = ease((u - 2.2) / 3.0)
    return 1.05 + 0.50 * k, CX, CY_WIDE + 8 + (CY_CLOSE - CY_WIDE - 8) * k


def path_text(t):
    return 1.55 + 0.03 * (1 - math.cos(2 * math.pi * t / 16)) / 2, CX, CY_CLOSE


def main(kling, arch, out):
    out = Path(out)
    cam = Cam(cv2.imread(arch))
    env = envelope_frames(kling, 2.15)
    n_env, xf = len(env), 21
    print('envelope frames', n_env)
    pet = Petals()
    # text clip: a breathing close view of the arch opening
    (out / 'env_arch_text').mkdir(parents=True, exist_ok=True)
    p = writer(out / 'env_arch_text' / 'background.mp4')
    for i in range(int(16 * FPS)):
        t = i / FPS
        z, cx, cy = path_text(t)
        f, s, cx, cy = cam.frame(z, cx, cy)
        sparkles(f, t, s, cx, cy)
        pet.draw(f, t)
        p.stdin.write(f.tobytes())
    close(p, out / 'env_arch_text' / 'background.mp4')
    # opening clip: the envelope opens, dissolves into the arch, the camera glides in
    (out / 'env_arch_open').mkdir(parents=True, exist_ok=True)
    p = writer(out / 'env_arch_open' / 'background.mp4')
    total = int(16 * FPS)
    for i in range(total):
        t = i / FPS
        u = (i - (n_env - xf)) / FPS                       # arch time, starts when the dissolve starts
        if i < n_env - xf:
            f = env[i]
        else:
            z, cx, cy = path_open(max(0.0, u))
            a, s, cx, cy = cam.frame(z, cx, cy)
            sparkles(a, t, s, cx, cy)
            pet.draw(a, t)
            if i < n_env:
                k = ease((i - (n_env - xf)) / xf)
                b = env[min(i, n_env - 1)]
                a = cv2.addWeighted(b, 1 - k, a, k, 0)
            f = a
        p.stdin.write(f.tobytes())
    close(p, out / 'env_arch_open' / 'background.mp4')


if __name__ == '__main__':
    main(*sys.argv[1:4])
