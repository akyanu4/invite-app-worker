"""Turn an animated couple clip (e.g. video_6: the couple walking towards us) into an arch-window clip
with transparency, for the "clip" slot in worker.py.

The clip's heads touch the top of its frame, so it is set on a dark canvas with room above, softened at
its edges, cut to an arch, and faded out at the bottom so the walkers melt into the card.

    python tools/make_couple_clip.py <in.mp4> worker/art/clips/couple_walk.webm [speed]
"""
import subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

src, dst = sys.argv[1], Path(sys.argv[2])
speed = float(sys.argv[3]) if len(sys.argv) > 3 else 0.7
W, H = 600, 1020          # window size
CW, CH = 480, 832         # clip size inside it
CX, CY = (W - CW) // 2, H - CH - 10
FPS = "30000/1001"


def arch_mask(w, h, inset=0, s=4):
    m = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(m)
    r = (w * s) // 2 - inset * s
    d.rectangle([inset * s, r + inset * s, w * s - inset * s, h * s], 255)
    d.ellipse([inset * s, inset * s, w * s - inset * s, 2 * r + inset * s], 255)
    return np.asarray(m.resize((w, h), Image.LANCZOS), np.float32) / 255


ys = np.arange(H)[:, None].astype(np.float32)
bottom = np.clip((H - ys) / 150, 0, 1)                    # fade out at the bottom
win = arch_mask(W, H) * bottom
ring = np.clip(arch_mask(W, H) - arch_mask(W, H, 7), 0, 1) * bottom

# the clip's own soft edges (not the bottom, which the window fades anyway)
ex = np.ones((CH, CW), np.float32)
xs = np.arange(CW)[None, :].astype(np.float32)
cy = np.arange(CH)[:, None].astype(np.float32)
ex *= np.clip(xs / 40, 0, 1) * np.clip((CW - 1 - xs) / 40, 0, 1) * np.clip(cy / 24, 0, 1)

# dark warm canvas with a little glow in the middle, like the clip's own background
gx = (np.arange(W)[None, :] - W / 2) / (W / 2)
gy = (ys - H * 0.45) / (H / 2)
glow = np.clip(1 - np.sqrt(gx ** 2 + gy ** 2), 0, 1)[..., None]
canvas = np.array([28, 23, 20], np.float32) + glow * np.array([70, 62, 52], np.float32)
gold = np.array([206, 168, 96], np.float32)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    (td / "in").mkdir(); (td / "out").mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf",
                    f"setpts=PTS/{speed},minterpolate=fps={FPS}:mi_mode=blend,scale={CW}:{CH}",
                    str(td / "in" / "%04d.png")], check=True)
    for f in sorted((td / "in").glob("*.png")):
        c = np.asarray(Image.open(f).convert("RGB"), np.float32)
        img = canvas.copy()
        a = ex[..., None]
        img[CY:CY + CH, CX:CX + CW] = img[CY:CY + CH, CX:CX + CW] * (1 - a) + c * a
        img = img * (1 - ring[..., None]) + gold * ring[..., None]
        alpha = np.maximum(win, ring)
        out = np.dstack([np.clip(img, 0, 255), alpha * 255]).astype(np.uint8)
        Image.fromarray(out, "RGBA").save(td / "out" / f.name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", FPS, "-i", str(td / "out" / "%04d.png"),
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30",
                    "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", str(dst)], check=True)
print("wrote", dst)
