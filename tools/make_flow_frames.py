"""Backgrounds for a framed design from one Google Flow clip (8 s, 720x1280: the frame comes alive, a sparkle swirl
circles it, petals fall, then the centre clears).

    intro.mp4       the clip from its start up to the moment its camera reaches its largest size (the story's first
                    scene plays it with no words)
    background.mp4  the clip's last seconds from <from>, held at that same largest size (the clip's own camera drift is
                    taken out) and looped with a soft blend, 14 s, so petals and sparkle keep drifting on every card.
                    There is no zoom, so nothing snaps or moves backward where one card fades into the next.
    flow.json       {"intro": seconds}: how long the intro runs before the first card

    python tools/make_flow_frames.py <clip.mp4> <template folder> [from=5.6]
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

src, out = sys.argv[1], Path(sys.argv[2])
start = float(sys.argv[3]) if len(sys.argv) > 3 else 5.6
out.mkdir(parents=True, exist_ok=True)
FPS = '30000/1001'
FPS_F = 30000 / 1001
TOTAL = 14.0
L = float(json.loads(subprocess.check_output(
    ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', src]))['format']['duration'])
big = 'scale=1080:1920:flags=lanczos,unsharp=5:5:0.5'
enc = ['-c:v', 'libx264', '-crf', '20', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an']


def run(args, dst):
    tmp = dst.with_name(dst.stem + '.part.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + args + enc + [str(tmp)], check=True)
    tmp.replace(dst)


def steady_tail(src, start, dst):  # returns the seconds (from <start>) where the camera is at its largest
    """The clip from <start> with its own camera pull-back taken out: Flow's camera sometimes drifts back near the end,
    which, replayed on every card and followed by the slow push-in, reads as moving backward. The picture's scale is
    measured on every frame (smoothed), and each frame is enlarged just enough to hold the scale it had at <start>."""
    W, H = 1080, 1920
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{start:.3f}', '-i', src, '-vf',
                          f'fps={FPS},{big}', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                         check=True, capture_output=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    small = [cv2.cvtColor(cv2.resize(f, (270, 480), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
             for f in frames]
    # the scale change over 6 frames at a time (frame to frame is too small for ECC to see, against the first frame
    # too big), turned into a rate per frame and added up
    K, n = 6, len(small)
    rate = np.zeros(n)
    for i in range(0, n - K):
        try:
            _, warp = cv2.findTransformECC(small[i], small[i + K], np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE,
                                           (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 150, 1e-6), None, 5)
            rate[i] = np.log(np.sqrt(abs(np.linalg.det(warp[:, :2])))) / K
        except cv2.error:
            rate[i] = rate[i - 1] if i else 0.0
    rate[n - K:] = rate[n - K - 1]
    scales = list(np.exp(np.concatenate([[0.0], np.cumsum(rate[:-1])])))
    t = np.arange(len(scales))
    fit = np.polyval(np.polyfit(t / len(t), scales, 7), t / len(t))  # petals and sparkle jitter the raw numbers: keep the trend
    comp = fit.max() / fit                         # hold the picture at the largest size it reaches: no border shows
    pk = int(np.argmax(fit))
    peak = pk / float(FPS_F)
    # the camera also slides sideways a little: measure that on the already enlarged pictures (outward from the peak
    # frame, each one starting from its neighbour's answer), smooth it, and take it out too
    def enlarged(g, c):
        m = np.array([[c, 0, (1 - c) * 135], [0, c, (1 - c) * 240]], np.float32)
        return cv2.warpAffine(g, m, (270, 480), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    flat = [enlarged(g, c) for g, c in zip(small, comp)]
    shift = np.zeros((n, 2))
    for order in (range(pk + 1, n), range(pk - 1, -1, -1)):
        warp = np.eye(2, 3, dtype=np.float32)
        for j in order:
            try:
                _, warp = cv2.findTransformECC(flat[pk], flat[j], warp, cv2.MOTION_TRANSLATION,
                                               (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 150, 1e-6), None, 5)
                shift[j] = warp[:, 2]
            except cv2.error:
                shift[j] = shift[j + (1 if j < pk else -1) * -1] if 0 <= j - (1 if j > pk else -1) < n else 0
    xs = np.arange(n) / n
    shift = np.stack([np.polyval(np.polyfit(xs, shift[:, k], 7), xs) for k in (0, 1)], 1)
    shift -= shift[pk]
    print(f'camera drift removed: first frame x{comp[0]:.3f}, slid {shift[0, 0] * 4:+.0f},{shift[0, 1] * 4:+.0f} px, scale',
          ' '.join(f'{x:.3f}' for x in comp[::10]))
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                             '-r', FPS, '-i', '-', '-c:v', 'libx264', '-crf', '10', '-preset', 'veryfast',
                             '-pix_fmt', 'yuv420p', str(dst)], stdin=subprocess.PIPE)
    for f, c, (tx, ty) in zip(frames, comp, shift * 4):  # (the pictures were measured at a quarter of the size)
        r = 1 / c  # the output pixel x takes the source at (x - centre) / c + centre + slide
        m = np.array([[r, 0, W / 2 * (1 - r) + tx * r], [0, r, H / 2 * (1 - r) + ty * r]], np.float32)
        proc.stdin.write(cv2.warpAffine(f, m, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                                        borderMode=cv2.BORDER_REPLICATE).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise SystemExit('ffmpeg failed')
    return peak, len(frames) / float(FPS_F)


with tempfile.TemporaryDirectory() as td:
    steady = Path(td) / 'steady.mp4'
    peak, seg = steady_tail(src, start, steady)
    handover = start + peak
    run(['-t', f'{handover:.3f}', '-i', src, '-vf', f'fps={FPS},{big},format=yuv420p'], out / 'intro.mp4')
    # one loop unit: the tail's last second is blended into its first, so the end joins the start; then repeated
    X = 0.8
    unit = Path(td) / 'unit.mp4'
    fc = (f'[0:v]split=3[a][b][c];[a]trim=start={seg - X:.3f}:end={seg:.3f},setpts=PTS-STARTPTS[tail];'
          f'[b]trim=end={X:.3f},setpts=PTS-STARTPTS[head];[c]trim=start={X:.3f}:end={seg - X:.3f},setpts=PTS-STARTPTS[mid];'
          f"[head][tail]blend=all_expr='A*min(T/{X},1)+B*(1-min(T/{X},1))'[join];"
          '[join][mid]concat=n=2:v=1:a=0,format=yuv420p[u]')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(steady), '-filter_complex', fc, '-map', '[u]',
                    '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', str(unit)], check=True)
    run(['-stream_loop', '-1', '-i', str(unit), '-t', f'{TOTAL:.3f}', '-vf', 'format=yuv420p'], out / 'background.mp4')
    (out / 'flow.json').write_text(json.dumps({'intro': round(handover, 3)}))
print('wrote', out / 'intro.mp4', out / 'background.mp4', f'(intro {handover:.2f} s)')
