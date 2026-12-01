"""Widens whatever stands in the middle of a vertical clip (a marble panel, a plaque) by stretching the centre and
gently squeezing the sides; the left and right edges stay where they are, so nothing is cut off.

    python tools/widen_middle.py in.mp4 out.mp4 [--gain 1.2] [--rows 0,1] [--feather 0.05]

--gain   how much wider the centre gets (1.2 = 20%)
--rows   the part of the height to widen, as fractions of the height (0,1 = all of it); outside it the picture is
         untouched, with a soft change over --feather of the height
"""
import argparse, math, subprocess
import numpy as np, cv2

ap = argparse.ArgumentParser()
ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--gain', type=float, default=1.2)
ap.add_argument('--rows', default='0,1')
ap.add_argument('--feather', type=float, default=0.05)
a = ap.parse_args()


def source_x(x, w, b):
    """For each output column x, the column to read: c + (w/2)(u - b sin(pi u)/pi); slope 1-b at the centre."""
    u = (x - w / 2) / (w / 2)
    return w / 2 + (w / 2) * (u - b * np.sin(np.pi * u) / np.pi)


cap = cv2.VideoCapture(a.src)
fps = cap.get(cv2.CAP_PROP_FPS)
W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
b = 1 - 1 / a.gain
r0, r1 = (float(v) for v in a.rows.split(','))
ys = np.arange(H, dtype=np.float32) / H
f = max(a.feather, 1e-3)
wy = np.clip(np.minimum((ys - r0) / f + 0.5, (r1 - ys) / f + 0.5), 0, 1) if (r0, r1) != (0, 1) else np.ones(H, np.float32)
wy = wy * wy * (3 - 2 * wy)
xs = np.arange(W, dtype=np.float32)
sx = source_x(xs, W, b)
mapx = (xs[None, :] + (sx - xs)[None, :] * wy[:, None]).astype(np.float32)
mapy = np.repeat(np.arange(H, dtype=np.float32)[:, None], W, 1)
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', f'{fps}',
                      '-i', '-', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-an', a.out],
                     stdin=subprocess.PIPE)
while True:
    ok, fr = cap.read()
    if not ok:
        break
    p.stdin.write(cv2.remap(fr, mapx, mapy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).tobytes())
p.stdin.close(); p.wait()
print(a.out)
