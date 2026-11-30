"""Animated openings: a short clip (about 3.5 s) played before the first card. Each one ends exactly on the
first card's background, so the invitation carries on without a jump.

    render_opening(kind, target_png, out_mp4, initials="A & S", script_font=..., caps_font=..., fps="30000/1001")

Kinds: envelope, curtain, shutters, scroll, jaali, petals, lanterns, giftbox, golddust.
Everything is drawn here (no outside pictures), in numpy/OpenCV, at 1080x1920.
"""
import math
import subprocess
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
KINDS = ["bismillah", "hallcard", "bluepetals", "envelope", "curtain", "shutters", "scroll", "jaali", "petals", "lanterns", "giftbox", "golddust"]
GOLD = np.array([212, 170, 92], np.float32)
GOLD_HI = np.array([250, 226, 160], np.float32)


# --------------------------------------------------------------------------- helpers
def ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def ease_out(u):
    u = min(1.0, max(0.0, u))
    return 1 - (1 - u) ** 3


def seg(t, a, b):
    """0 before a, 1 after b, linear between."""
    return min(1.0, max(0.0, (t - a) / max(1e-6, b - a)))


def blend(a, b, k):
    return a * (1 - k) + b * k


def over(dst, rgb, alpha):
    """Paints rgb (h, w, 3) with alpha (h, w) 0..1 over dst in place."""
    a = alpha[..., None]
    dst[:] = dst * (1 - a) + rgb * a


def radial(h, w, cx, cy, r):
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    return np.clip(1 - np.hypot(xs - cx, ys - cy) / r, 0, 1)


def paper(h, w, base, seed=1, grain=7):
    rng = np.random.default_rng(seed)
    n = cv2.GaussianBlur(rng.normal(0, 1, (h // 4 + 1, w // 4 + 1)).astype(np.float32), (0, 0), 2)
    n = cv2.resize(n, (w, h)) * grain
    return np.clip(np.array(base, np.float32)[None, None] + n[..., None], 0, 255)


def text_mask(text, font_path, size, w, h):
    im = Image.new("L", (w, h), 0)
    f = ImageFont.truetype(str(font_path), size)
    d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), text, font=f)
    d.text(((w - (bb[2] - bb[0])) / 2 - bb[0], (h - (bb[3] - bb[1])) / 2 - bb[1]), text, font=f, fill=255)
    return np.asarray(im, np.float32) / 255


def gold_fill(mask):
    """Gold colour with a top-to-bottom sheen for a mask (h, w)."""
    h, w = mask.shape
    t = np.linspace(0, 1, h)[:, None, None]
    return np.broadcast_to(blend(GOLD_HI, GOLD, t), (h, w, 3)).astype(np.float32)


class Writer:
    def __init__(self, out, fps):
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", fps,
             "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)],
            stdin=subprocess.PIPE)

    def put(self, frame):
        self.p.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())

    def close(self):
        self.p.stdin.close()
        if self.p.wait() != 0:
            raise RuntimeError("ffmpeg failed while writing the opening")


def _bg_dim(target):
    """The first card, blurred and dimmed: the room behind the envelope, box or book."""
    b = cv2.GaussianBlur(target, (0, 0), 18)
    return b * 0.55


# --------------------------------------------------------------------------- 1. envelope
def envelope(t, T, target, ctx):
    frame = ctx.setdefault("bg", _bg_dim(target)).copy()
    ew, eh = 960, 660
    cx, cy = W // 2, int(H * 0.56)
    x0, y0 = cx - ew // 2, cy - eh // 2
    open_u = ease(seg(t, 1.0, 1.8))      # flap opens
    slide_u = ease(seg(t, 1.8, 2.7))     # card slides up out of the envelope
    grow_u = ease(seg(t, 2.6, 3.4))      # card grows to fill the screen
    drop_u = ease(seg(t, 2.6, 3.3))      # envelope falls away
    env_dy = int(drop_u * 1300)
    body = ctx.setdefault("env", paper(eh, ew, (238, 226, 205), 3))
    # the card inside (the first card, small)
    cw = int(ew * 0.86)
    ch = int(cw * H / W)
    card = cv2.resize(target, (cw, ch), interpolation=cv2.INTER_AREA)
    card_top = int(y0 + 40 - slide_u * (ch * 0.62))
    def draw_flap():
        # the top flap: closed it points down; it folds up as it opens (seen from inside: lighter)
        apex = by0 + int(eh * 0.58 - open_u * eh * 1.12)
        flap = np.zeros((H, W), np.float32)
        cv2.fillPoly(flap, [np.array([[x0, by0], [x0 + ew, by0], [cx, apex]], np.int32)], 1.0)
        flap = cv2.GaussianBlur(flap, (0, 0), 0.8)
        tone = 1.0 if open_u < 0.5 else 1.08
        shadow = cv2.GaussianBlur(np.roll(flap, 10, 0), (0, 0), 10) * 0.3 * (1 - open_u)
        over(frame, np.zeros_like(frame), shadow)
        flap_tex = ctx.setdefault("flap", paper(H, W, (238, 226, 205), 7))
        over(frame, np.clip(flap_tex * (0.9 if open_u < 0.5 else 1.0) * tone + 6, 0, 255), flap)

    # back of the envelope
    by0 = y0 + env_dy
    if by0 < H:
        frame[max(0, by0):min(H, by0 + eh), x0:x0 + ew] = (body * 0.86)[max(0, -by0):min(eh, H - by0)]
    if by0 < H and open_u >= 0.5:  # an open flap stands behind the card
        draw_flap()
    # the card, while it is still small (hidden until the flap is open)
    if grow_u <= 0 and open_u > 0.45:
        ys, ye = card_top, card_top + ch
        clip_bottom = by0 + int(eh * 0.55)  # the front pocket hides the lower part
        ye_vis = min(ye, clip_bottom)
        if ye_vis > ys:
            sub = card[: ye_vis - ys]
            yy0 = max(0, ys)
            frame[yy0:ye_vis, cx - cw // 2:cx - cw // 2 + cw] = sub[yy0 - ys:]
    # front pocket (two side triangles and the bottom one) with soft fold shading
    if by0 < H:
        pocket = np.zeros((H, W), np.float32)
        pts = np.array([[x0, by0 + eh], [x0, by0 + int(eh * 0.25)], [cx, by0 + int(eh * 0.6)],
                        [x0 + ew, by0 + int(eh * 0.25)], [x0 + ew, by0 + eh]], np.int32)
        cv2.fillPoly(pocket, [pts], 1.0)
        pocket = cv2.GaussianBlur(pocket, (0, 0), 0.8)
        full = np.zeros((H, W, 3), np.float32)
        yy0, yy1 = max(0, by0), min(H, by0 + eh)
        full[yy0:yy1, x0:x0 + ew] = body[yy0 - by0:yy1 - by0]
        shade = np.ones((H, W), np.float32)
        cv2.line(shade, (x0, by0 + eh), (cx, by0 + int(eh * 0.6)), 0.8, 6)
        cv2.line(shade, (x0 + ew, by0 + eh), (cx, by0 + int(eh * 0.6)), 0.8, 6)
        shade = cv2.GaussianBlur(shade, (0, 0), 4)
        over(frame, full * shade[..., None], pocket)
        if open_u < 0.5:
            draw_flap()
        # gold wax seal with the initials, on the flap's tip until it opens
        if open_u < 0.35:
            k = 1 - seg(open_u, 0.1, 0.35)
            seal = ctx.setdefault("seal", _seal(ctx))
            s = seal.shape[0]
            sy, sx = by0 + int(eh * 0.58) - s // 2 - int(open_u * 120), cx - s // 2
            if 0 <= sy < H - s:
                over(frame[sy:sy + s, sx:sx + s], seal[..., :3], seal[..., 3] * k)
    # the card grows to the full screen
    if grow_u > 0:
        sc = blend(cw / W, 1.0, grow_u)
        gw, gh = int(W * sc), int(H * sc)
        big = cv2.resize(target, (gw, gh))
        top = int(blend(card_top, 0, grow_u))
        left = (W - gw) // 2
        yy0, yy1 = max(0, top), min(H, top + gh)
        frame[yy0:yy1, left:left + gw] = big[yy0 - top:yy1 - top]
    return frame


def _seal(ctx):
    s = 200
    m = radial(s, s, s / 2, s / 2, s / 2)
    rim = (m > 0.02).astype(np.float32)
    rim = cv2.GaussianBlur(rim, (0, 0), 1.2)
    col = np.zeros((s, s, 3), np.float32)
    col[:] = (150, 32, 40)  # deep red wax
    col *= (0.75 + 0.45 * radial(s, s, s * 0.4, s * 0.35, s * 0.7))[..., None]
    letters = text_mask(ctx["initials"], ctx["script"], 84, s, s)
    gl = gold_fill(letters)
    out = np.dstack([col, rim])
    over(out[..., :3], gl, letters)
    return out


# --------------------------------------------------------------------------- 2. curtain
def _drape(w, h, colour, seed):
    xs = np.arange(w, dtype=np.float32)
    folds = 0.62 + 0.38 * (0.5 + 0.5 * np.sin(xs / w * 2 * np.pi * 7 + seed)) ** 1.5
    tex = np.ones((h, w, 3), np.float32) * np.array(colour, np.float32)
    tex *= folds[None, :, None]
    tex *= np.linspace(1.08, 0.82, h)[:, None, None]
    return tex


def curtain(t, T, target, ctx):
    frame = target.copy()
    u = ease(seg(t, 0.9, 2.7))
    away = ease(seg(t, 2.6, 3.4))  # finally the bunched drapes slide out of sight
    half = W // 2
    tex = ctx.setdefault("drape", _drape(half, H, (128, 22, 36), 0.0))
    for side in (0, 1):
        wcur = int(blend(half + 20, 90, u) * (1 - away))
        if wcur < 16:
            continue
        # bunch the folds: squeeze the texture into the narrower width
        part = cv2.resize(tex, (max(2, wcur), H))
        # the inner edge lifts a little as it is drawn back
        lift = (np.linspace(0, 1, wcur) ** 2 if side == 0 else np.linspace(1, 0, wcur) ** 2) * u * 160
        x0 = 0 if side == 0 else W - wcur
        mask = np.ones((H, wcur), np.float32)
        ys = np.arange(H)[:, None]
        mask *= (ys < H - lift[None, :]).astype(np.float32)
        edge = np.zeros(wcur, np.float32)
        edge[(-30 if side == 0 else 0):(None if side == 0 else 30)] = 1
        sh = cv2.GaussianBlur(mask, (0, 0), 1)
        fr = frame[:, x0:x0 + wcur]
        shadow = cv2.GaussianBlur(sh, (0, 0), 25) * 0.45
        over(fr, np.zeros_like(fr), shadow)
        col = part * (1 - 0.25 * edge[None, :, None])
        over(fr, col, sh)
        # gold fringe on the inner edge
        fx = wcur - 14 if side == 0 else 0
        frame[:, x0 + fx:x0 + fx + 14] = np.where(sh[:, fx:fx + 14, None] > 0.5,
                                                   GOLD[None, None] * (0.8 + 0.2 * np.sin(np.arange(H) / 6))[:, None, None],
                                                   frame[:, x0 + fx:x0 + fx + 14])
    # valance with gold trim along the top
    val = int(blend(200, 0, ease(seg(t, 2.4, 3.3))))
    if val > 0:
        vt = _drape(W, val, (110, 18, 30), 1.0)
        frame[:val] = vt
        frame[max(0, val - 16):val] = GOLD
    return frame


# --------------------------------------------------------------------------- 3. jharokha shutters
def _shutter(w, h, seed):
    wood = paper(h, w, (110, 66, 38), seed, grain=10)
    grain = 0.9 + 0.1 * np.sin(np.arange(w, dtype=np.float32)[None, :] / 3.0 + np.arange(h)[:, None] / 90)
    wood *= grain[..., None]
    m = 36
    for (yy0, yy1) in ((m, h // 2 - m // 2), (h // 2 + m // 2, h - m)):
        inner = np.zeros((h, w), np.uint8)
        cv2.rectangle(inner, (m, yy0), (w - m, yy1), 1, -1)
        cv2.ellipse(inner, (w // 2, yy0 + 140), (w // 2 - m, 140), 0, 180, 360, 0, -1)
        cv2.rectangle(inner, (m, yy0), (w - m, yy0 + 140), 0, -1)
        cv2.ellipse(inner, (w // 2, yy0 + 140), (w // 2 - m, 140), 0, 180, 360, 1, -1)
        inn = inner.astype(np.float32)
        wood = wood * (1 - inn[..., None] * 0.22)
        edge = cv2.morphologyEx(inner, cv2.MORPH_GRADIENT, np.ones((7, 7), np.uint8)).astype(np.float32)
        over(wood, np.broadcast_to(GOLD, wood.shape), cv2.GaussianBlur(edge, (0, 0), 1) * 0.9)
        # a carved lattice inside each panel
        lat = np.zeros((h, w), np.uint8)
        for k in range(-h, w + h, 46):
            cv2.line(lat, (k, yy0), (k + (yy1 - yy0), yy1), 1, 3)
            cv2.line(lat, (k, yy1), (k + (yy1 - yy0), yy0), 1, 3)
        lat = lat.astype(np.float32) * inn
        wood = wood * (1 - lat[..., None] * 0.45)
    for yy in (90, h // 2, h - 90):  # brass studs
        for xx in (m // 2, w - m // 2):
            cv2.circle(wood, (xx, yy), 9, tuple(float(v) for v in GOLD_HI), -1)
    return wood


def shutters(t, T, target, ctx):
    frame = target.copy()
    u = ease(seg(t, 0.8, 2.9))
    half = W // 2
    for side in (0, 1):
        panel = ctx.setdefault(f"sh{side}", _shutter(half, H, 5 + side))
        ang = u * math.radians(100)
        wv = half * math.cos(ang)
        if wv < 4:
            continue
        persp = 0.12 * math.sin(ang)  # the outer edge looks taller as it swings towards us
        if side == 0:
            dst = np.float32([[0, 0], [wv, -H * persp], [wv, H * (1 + persp)], [0, H]])
        else:
            dst = np.float32([[W - wv, -H * persp], [W, 0], [W, H], [W - wv, H * (1 + persp)]])
        src = np.float32([[0, 0], [half, 0], [half, H], [0, H]])
        M = cv2.getPerspectiveTransform(src, dst)
        warped = cv2.warpPerspective(panel, M, (W, H))
        mask = cv2.warpPerspective(np.ones((H, half), np.float32), M, (W, H))
        dark = 1 - 0.45 * math.sin(ang)
        over(frame, np.zeros_like(frame), cv2.GaussianBlur(mask, (0, 0), 20) * 0.35 * (1 - u))
        over(frame, warped * dark, mask)
    # a carved arch frame stays a moment, then fades
    fa = 1 - ease(seg(t, 2.6, 3.4))
    if fa > 0:
        arch = ctx.setdefault("arch", _arch_frame())
        over(frame, arch[..., :3], arch[..., 3] * fa)
    return frame


def _arch_frame():
    m = np.ones((H, W), np.uint8)
    cv2.rectangle(m, (70, 420), (W - 70, H - 70), 0, -1)
    cv2.ellipse(m, (W // 2, 420), (W // 2 - 70, 330), 0, 180, 360, 0, -1)
    a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.5)
    col = paper(H, W, (120, 74, 42), 9, 9)
    edge = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((9, 9), np.uint8)).astype(np.float32)
    over(col, np.broadcast_to(GOLD, col.shape), edge)
    return np.dstack([col, a])


# --------------------------------------------------------------------------- 4. scroll
def scroll(t, T, target, ctx):
    frame = ctx.setdefault("bg", _bg_dim(target)).copy()
    u = ease(seg(t, 0.6, 2.6))
    gone = ease(seg(t, 2.6, 3.4))
    half = int(blend(18, H / 2 + 60, u))
    cy = H // 2
    y0, y1 = max(0, cy - half), min(H, cy + half)
    parch = ctx.setdefault("parch", paper(H, W, (236, 220, 186), 4, 9))
    inner = blend(parch, target, 0.35 + 0.65 * gone)
    # the unrolled part shows the first card on old paper
    frame[y0:y1] = blend(inner[y0:y1], target[y0:y1], gone)
    # the rolls: thick paper cylinders with gold end caps
    for ry in (cy - half, cy + half):
        ry = int(ry + (-1 if ry < cy else 1) * gone * 260)
        if -60 < ry < H + 60:
            r = 34
            ys = np.arange(-r, r + 1)
            shade = np.sqrt(np.clip(1 - (ys / r) ** 2, 0, 1))[:, None, None]
            roll = np.broadcast_to(np.array((226, 205, 165), np.float32), (len(ys), W - 80, 3)) * (0.55 + 0.5 * shade)
            a0 = max(0, ry - r)
            a1 = min(H, ry + r + 1)
            if a1 > a0:
                frame[a0:a1, 40:W - 40] = roll[a0 - (ry - r):a1 - (ry - r)]
                for x in (14, W - 54):
                    frame[a0:a1, x:x + 40] = (GOLD * (0.6 + 0.6 * shade))[a0 - (ry - r):a1 - (ry - r)]
    return frame


# --------------------------------------------------------------------------- 5. jaali screen
def _jaali_mask():
    tile = 120
    t = np.zeros((tile, tile), np.uint8)
    c = tile // 2
    pts = []
    for k in range(16):  # an eight-pointed star
        r = 50 if k % 2 == 0 else 24
        a = k * math.pi / 8
        pts.append([c + r * math.cos(a), c + r * math.sin(a)])
    cv2.fillPoly(t, [np.array(pts, np.int32)], 1)
    for (x, y) in ((0, 0), (tile, 0), (0, tile), (tile, tile)):
        cv2.circle(t, (x, y), 15, 1, -1)
    holes = np.tile(t, (H // tile + 2, W // tile + 2))[:H, :W].astype(np.float32)
    return cv2.GaussianBlur(holes, (0, 0), 1.2)


def jaali(t, T, target, ctx):
    holes = ctx.setdefault("holes", _jaali_mask())
    marble = ctx.setdefault("marble", paper(H, W, (214, 204, 186), 6, 6))
    glow = ease(seg(t, 0.2, 1.6))
    warm = np.array([255, 214, 140], np.float32)
    light = np.clip(blend(np.full_like(target, 40), warm, glow) * 0.8 + cv2.GaussianBlur(target, (0, 0), 6) * 0.3 * glow, 0, 255)
    # the screen: solid marble with the light coming through the star-shaped holes
    screen = marble * (1 - holes[..., None]) + light * holes[..., None]
    rim = cv2.GaussianBlur(holes, (0, 0), 4) - holes
    screen = screen - np.clip(rim, 0, 1)[..., None] * 40
    d = ease(seg(t, 1.8, 3.3))  # dissolves from the middle outward
    reveal = np.clip((radial(H, W, W / 2, H / 2, 1300) - (1 - d * 1.3)) * 4, 0, 1) if d > 0 else 0
    out = screen * (1 - np.asarray(reveal)[..., None] if d > 0 else 1) + (target * np.asarray(reveal)[..., None] if d > 0 else 0)
    return out


# --------------------------------------------------------------------------- 6. rose petal shower
def petals(t, T, target, ctx):
    if ctx.get("blue"):  # the first card's own pale colours behind the petals
        bg = ctx.setdefault("bgp", np.clip(cv2.GaussianBlur(target, (0, 0), 30) * 0.6 + 255 * 0.4, 0, 255))
    else:
        bg = ctx.setdefault("bgp", paper(H, W, (246, 236, 228), 8, 5))
    rev = ease(seg(t, 1.9, 3.2))
    frame = blend(bg, target, rev)
    rng = ctx.setdefault("rng", np.random.default_rng(11))
    ps = ctx.setdefault("ps", [(rng.uniform(0, W), rng.uniform(-H, 0), rng.uniform(140, 320), rng.uniform(0, 6.3),
                                rng.uniform(14, 30), rng.choice([0, 1, 2])) for _ in range(90)])
    cols = ([(40, 80, 150), (150, 190, 230), (250, 250, 252)] if ctx.get("blue")
            else [(206, 92, 118), (236, 160, 176), (182, 40, 70)])
    for x, y, v, ph, sz, c in ps:
        yy = y + v * t * 1.6
        xx = x + 40 * math.sin(t * 2 + ph)
        if -40 < yy < H + 40:
            ang = (t * 90 + ph * 57) % 180
            cv2.ellipse(frame, (int(xx), int(yy)), (int(sz), int(sz * 0.6)), ang, 0, 360,
                        tuple(float(k) for k in cols[c]), -1, cv2.LINE_AA)
    # the initials appear in gold, then melt into the card
    ia = ease(seg(t, 0.5, 1.3)) * (1 - ease(seg(t, 2.0, 2.8)))
    if ia > 0:
        m = ctx.setdefault("ini", text_mask(ctx["initials"], ctx["script"], 230, W, 600))
        y0 = H // 2 - 300
        fill = np.broadcast_to(np.array([22, 104, 140], np.float32), (600, W, 3)) if ctx.get("blue") else gold_fill(m) * 0.95
        over(frame[y0:y0 + 600], fill, m * ia)
    return frame


# --------------------------------------------------------------------------- 7. lanterns
def _lantern(h=200):
    w = int(h * 0.55)
    m = np.zeros((h, w), np.uint8)
    body = np.array([[w * 0.5, 0], [w * 0.85, h * 0.25], [w * 0.8, h * 0.8], [w * 0.5, h], [w * 0.2, h * 0.8],
                     [w * 0.15, h * 0.25]], np.int32)
    cv2.fillPoly(m, [body], 1)
    frame_lines = np.zeros((h, w), np.uint8)
    cv2.polylines(frame_lines, [body], True, 1, 4)
    for k in (0.25, 0.8):
        cv2.line(frame_lines, (int(w * 0.15), int(h * k)), (int(w * 0.85), int(h * k)), 1, 3)
    cv2.line(frame_lines, (w // 2, 0), (w // 2, h), 1, 2)
    return m.astype(np.float32), frame_lines.astype(np.float32)


def lanterns(t, T, target, ctx):
    night = ctx.setdefault("night", np.broadcast_to(
        np.linspace(np.array([10, 14, 34], np.float32), np.array([30, 22, 40], np.float32), H)[:, None, :],
        (H, W, 3)).copy())
    rev = ease(seg(t, 2.5, 3.4))
    frame = blend(night, target, rev)
    body, lines = ctx.setdefault("lant", _lantern())
    lh, lw = body.shape
    xs = [120, 300, 480, 660, 840, 980]
    hang = [380, 560, 300, 520, 360, 600]
    glow_all = np.zeros((H, W), np.float32)
    for k, (x, hy) in enumerate(zip(xs, hang)):
        on = ease(seg(t, 0.3 + k * 0.28, 0.6 + k * 0.28))
        x0 = int(x - lw / 2)
        y0 = int(hy - lh / 2)
        if rev < 1:
            cv2.line(frame, (int(x), 0), (int(x), y0), tuple(float(v) for v in GOLD * 0.7 * (1 - rev) + frame[5, int(x)] * rev), 2, cv2.LINE_AA)
        col = blend(np.array([60, 40, 30], np.float32), np.array([255, 196, 96], np.float32), on)
        fr = frame[y0:y0 + lh, x0:x0 + lw]
        over(fr, np.broadcast_to(col, fr.shape), body * (1 - rev))
        over(fr, np.broadcast_to(GOLD, fr.shape), lines * (1 - rev))
        if on > 0:
            glow_all += radial(H, W, x, hy, 260) ** 2 * on
    frame += (glow_all[..., None] * np.array([255, 170, 70], np.float32) * 0.55) * (1 - rev)
    return frame


# --------------------------------------------------------------------------- 8. gift box
def giftbox(t, T, target, ctx):
    frame = ctx.setdefault("bg", _bg_dim(target)).copy()
    bw = 560
    cx, cy = W // 2, int(H * 0.62)
    lid_u = ease_out(seg(t, 1.0, 1.9))
    rise = ease(seg(t, 1.6, 2.6))
    grow = ease(seg(t, 2.5, 3.4))
    box_c = np.array([196, 44, 74], np.float32)
    rib = np.array([250, 224, 150], np.float32)
    # the card rises out of the box, then fills the screen
    cw = int(bw * 0.8)
    ch = int(cw * H / W)
    if rise > 0:
        sc = blend(cw / W, 1.0, grow)
        gw, gh = int(W * sc), int(H * sc)
        top = int(blend(cy - bw // 2 - rise * (ch * 0.7), 0, grow))
        big = cv2.resize(target, (gw, gh))
        left = (W - gw) // 2
        yy0, yy1 = max(0, top), min(H, top + gh)
        if grow < 1:
            yy1 = min(yy1, cy - bw // 2 + 10) if grow == 0 else yy1
        if yy1 > yy0:
            frame[yy0:yy1, left:left + gw] = big[yy0 - top:yy1 - top]
    if grow < 1:
        a = 1 - grow
        x0, y0 = cx - bw // 2, cy - bw // 2
        box = np.broadcast_to(box_c, (bw, bw, 3)) * np.linspace(1.05, 0.8, bw)[:, None, None]
        over(frame[y0:y0 + bw, x0:x0 + bw], box, np.full((bw, bw), a, np.float32))
        frame[y0:y0 + bw, cx - 30:cx + 30] = blend(frame[y0:y0 + bw, cx - 30:cx + 30], rib, a)
        # the lid lifts and tips away
        ly = int(y0 - 70 - lid_u * 900)
        lx = int(x0 - 30 + lid_u * 380)
        lw_, lh_ = bw + 60, 110
        if -lh_ < ly < H:
            lid = np.zeros((lh_, lw_, 3), np.float32) + box_c * 1.1
            lid[:, lw_ // 2 - 30:lw_ // 2 + 30] = rib
            M = cv2.getRotationMatrix2D((lw_ / 2, lh_ / 2), -lid_u * 35, 1.0)
            canvas = np.zeros((H, W, 3), np.float32)
            mask = np.zeros((H, W), np.float32)
            tmp = cv2.warpAffine(lid, M, (lw_, lh_))
            tm = cv2.warpAffine(np.ones((lh_, lw_), np.float32), M, (lw_, lh_))
            ya0, ya1 = max(0, ly), min(H, ly + lh_)
            xa0, xa1 = max(0, lx), min(W, lx + lw_)
            if ya1 > ya0 and xa1 > xa0:
                canvas[ya0:ya1, xa0:xa1] = tmp[ya0 - ly:ya1 - ly, xa0 - lx:xa1 - lx]
                mask[ya0:ya1, xa0:xa1] = tm[ya0 - ly:ya1 - ly, xa0 - lx:xa1 - lx]
                over(frame, canvas, mask * a)
            if lid_u < 0.15:  # the bow
                for sgn in (-1, 1):
                    cv2.ellipse(frame, (cx + sgn * 60, ly + 10), (70, 40), sgn * 20, 0, 360,
                                tuple(float(v) for v in rib), -1, cv2.LINE_AA)
        burst = (1 - abs(seg(t, 1.6, 2.4) * 2 - 1)) * a
        if burst > 0:
            frame += radial(H, W, cx, y0, 700)[..., None] ** 2 * 255 * 0.6 * burst
    return frame


# --------------------------------------------------------------------------- 10. gold dust
def golddust(t, T, target, ctx):
    night = ctx.setdefault("dark", cv2.GaussianBlur(target, (0, 0), 25) * 0.18)
    rev = ease(seg(t, 2.5, 3.4))
    frame = blend(night, target, rev)
    if "pts" not in ctx:
        m = text_mask(ctx["initials"], ctx["script"], 260, W, 700)
        ys, xs = np.nonzero(m > 0.5)
        rng = np.random.default_rng(4)
        pick = rng.choice(len(xs), size=min(1800, len(xs)), replace=False)
        ctx["pts"] = np.stack([xs[pick], ys[pick] + H // 2 - 350], 1).astype(np.float32)
        n = len(pick)
        ctx["start_r"] = rng.uniform(500, 1100, n)
        ctx["start_a"] = rng.uniform(0, 2 * np.pi, n)
        ctx["size"] = rng.uniform(1.5, 3.5, n)
    pts = ctx["pts"]
    u = ease(seg(t, 0.2, 1.8))           # swirl in to form the initials
    out_u = ease(seg(t, 2.3, 3.3))       # then burst outward
    a = ctx["start_a"] + (1 - u) * 3.0
    r = ctx["start_r"] * (1 - u)
    x = pts[:, 0] + np.cos(a) * r
    y = pts[:, 1] + np.sin(a) * r
    if out_u > 0:
        dx, dy = x - W / 2, y - H / 2
        x = x + dx * out_u * 2.2
        y = y + dy * out_u * 2.2
    layer = np.zeros((H, W), np.float32)
    xi, yi = x.astype(int), y.astype(int)
    ok = (xi >= 2) & (xi < W - 2) & (yi >= 2) & (yi < H - 2)
    np.add.at(layer, (yi[ok], xi[ok]), 1.0)
    layer = cv2.GaussianBlur(layer, (0, 0), 2.2) * 10
    layer += cv2.GaussianBlur(layer, (0, 0), 12) * 1.5
    a_layer = np.clip(layer, 0, 1) * (1 - out_u * 0.8)
    over(frame, np.broadcast_to(GOLD_HI, frame.shape), a_layer)
    return frame


def bluepetals(t, T, target, ctx):
    ctx["blue"] = True
    return petals(t, T, target, ctx)


# --------------------------------------------------------------------------- 11. card in a palace hall
PAINTED_HALL = Path(__file__).resolve().parent / "art" / "openings" / "palace_hall.jpg"


def _hall():
    """A warm palace hall: cream walls, gold pillars, drapes at the sides, a chandelier glow, a shiny floor."""
    ys = np.linspace(0, 1, H)[:, None, None]
    wall = blend(np.array([214, 196, 168], np.float32), np.array([150, 120, 88], np.float32), ys)
    img = np.broadcast_to(wall, (H, W, 3)).copy()
    floor_y = int(H * 0.68)
    fl = np.linspace(0, 1, H - floor_y)[:, None, None]
    img[floor_y:] = blend(np.array([196, 176, 146], np.float32), np.array([120, 96, 70], np.float32), fl)
    for x in (150, 330, W - 330, W - 150):  # pillars
        cv2.rectangle(img, (x - 34, 120), (x + 34, floor_y), (226, 206, 170), -1)
        cv2.rectangle(img, (x - 34, 120), (x - 26, floor_y), (180, 150, 100), -1)
        cv2.rectangle(img, (x - 48, 100), (x + 48, 130), (200, 168, 110), -1)
    # arches between the pillars
    for a, b in ((150, 330), (W - 330, W - 150)):
        cv2.ellipse(img, ((a + b) // 2, 260), ((b - a) // 2, 120), 0, 180, 360, (180, 150, 100), 6)
    drape = _drape(220, H, (150, 116, 80), 2.0)
    img[:, :220] = blend(img[:, :220], drape, 0.9)
    img[:, W - 220:] = blend(img[:, W - 220:], drape[:, ::-1], 0.9)
    img += (radial(H, W, W / 2, 200, 520) ** 2)[..., None] * np.array([90, 80, 50], np.float32)  # chandelier light
    for k in range(9):  # chandelier
        cx = W / 2 + (k - 4) * 34
        cv2.line(img, (int(cx), 150), (int(W / 2), 60), (220, 190, 120), 2, cv2.LINE_AA)
        cv2.circle(img, (int(cx), 160 + abs(k - 4) * 6), 7, (255, 240, 200), -1, cv2.LINE_AA)
    # reflection of the room on the floor
    refl = cv2.flip(img[floor_y - (H - floor_y):floor_y], 0)
    img[floor_y:] = blend(img[floor_y:], cv2.GaussianBlur(refl, (0, 0), 6), 0.25)
    return np.clip(img, 0, 255)


def hallcard(t, T, target, ctx):
    """The invitation stands on an easel in a palace hall; the words appear on it, then the camera moves in
    until the card fills the screen."""
    painted = PAINTED_HALL.exists()  # a painted palace hall with an empty easel, if the art is installed
    if "hall" not in ctx:
        ctx["hall"] = (np.asarray(Image.open(PAINTED_HALL).convert("RGB").resize((W, H)), np.float32)
                       if painted else _hall())
    hall = ctx["hall"]
    zoom = ease(seg(t, 1.9, 3.3))
    cw = int(W * (0.30 if painted else 0.40))
    ch = int(cw * H / W)
    cx, cy = (W // 2, 1545 - ch // 2) if painted else (W // 2, int(H * 0.47))
    k = cw / (W * 0.40)  # text sizes follow the card's size
    frame = hall.copy()
    # easel legs (the painted hall has its own easel)
    for dx in (() if painted else (-cw // 3, cw // 3)):
        cv2.line(frame, (cx + dx, cy + ch // 2 - 10), (cx + int(dx * 1.6), int(H * 0.78)), (110, 76, 44), 10, cv2.LINE_AA)
    if not painted:
        cv2.line(frame, (cx, cy), (cx, int(H * 0.8)), (110, 76, 44), 8, cv2.LINE_AA)
    # the card: the first card dimmed to a plain cream face with the title words, until the words fade in
    card = ctx.setdefault("card", cv2.resize(target, (cw, ch), interpolation=cv2.INTER_AREA))
    plain = ctx.setdefault("plain", np.clip(cv2.GaussianBlur(card, (0, 0), 14) * 0.25 + 190, 0, 255))
    face = plain.copy()
    if "words" not in ctx:  # sized to fit the card with a margin
        ws = int(78 * k)
        while ws > 20 and ImageFont.truetype(str(ctx["script"]), ws).getbbox("Wedding Invitation")[2] > cw * 0.86:
            ws -= 2
        ctx["words"] = text_mask("Wedding Invitation", ctx["script"], ws, cw, int(140 * k))
    words = ctx["words"]
    ini = ctx.setdefault("ini2", text_mask(ctx["initials"], ctx["script"], int(140 * k), cw, int(170 * k)))
    wa = ease(seg(t, 0.5, 1.3))
    ia = ease(seg(t, 0.9, 1.7))
    ink = np.array([120, 40, 52], np.float32)
    y1 = ch // 2 - int(170 * k)
    hw, hi = words.shape[0], ini.shape[0]
    over(face[y1:y1 + hw], np.broadcast_to(ink, (hw, cw, 3)), words * wa)
    y2 = y1 + int(150 * k)
    over(face[y2:y2 + hi], gold_fill(ini) * 0.9, ini * ia)
    # gold frame
    cv2.rectangle(face, (6, 6), (cw - 7, ch - 7), tuple(float(v) for v in GOLD), 5)
    face = blend(face, card, ease(seg(t, 1.7, 2.6)))  # the card's real face shows as the camera arrives
    # shadow + card on the hall
    shadow = np.zeros((H, W), np.float32)
    cv2.rectangle(shadow, (cx - cw // 2 + 14, cy - ch // 2 + 18), (cx + cw // 2 + 14, cy + ch // 2 + 18), 1.0, -1)
    over(frame, np.zeros_like(frame), cv2.GaussianBlur(shadow, (0, 0), 14) * 0.4)
    frame[cy - ch // 2:cy - ch // 2 + ch, cx - cw // 2:cx - cw // 2 + cw] = face
    if zoom > 0:  # camera moves in to the card
        sc = blend(1.0, W / cw, zoom)
        M = np.float32([[sc, 0, W / 2 - cx * sc], [0, sc, H / 2 - cy * sc]])
        frame = cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        frame = blend(frame, target, ease(seg(t, 3.0, 3.45)))
    return frame


BISMILLAH = Path(__file__).resolve().parent / "art" / "calligraphy" / "bismillah.png"


def bismillah(t, T, target, ctx):
    """Gold Bismillah written on deep emerald, right to left with a glowing pen point; it rises and fades, the
    couple's initials appear in gold, and a soft light opens onto the first card."""
    if "bg" not in ctx:
        bg = paper(H, W, (18, 58, 46), 11, 5)
        bg = bg * (0.55 + 0.6 * radial(H, W, W / 2, H * 0.45, 1250)[..., None])
        holes = _jaali_mask()  # a faint gold lattice behind
        ctx["bg"] = np.clip(bg + holes[..., None] * GOLD * 0.07 * (1 - radial(H, W, W / 2, H * 0.45, 900))[..., None],
                            0, 255)
        a = np.asarray(Image.open(BISMILLAH).convert("RGBA"), np.float32)[..., 3] / 255
        bw = int(W * 0.84)
        ctx["bm"] = cv2.resize(a, (bw, int(a.shape[0] * bw / a.shape[1])), interpolation=cv2.INTER_AREA)
        ctx["ini"] = text_mask(ctx["initials"], ctx["script"], 230, W, 330)
    frame = ctx["bg"].copy()
    bm = ctx["bm"]
    bh, bw = bm.shape
    u = ease_out(seg(t, 0.25, 1.9))  # how far the pen has written (right to left)
    rise = ease(seg(t, 2.0, 2.7))
    fade = 1 - ease(seg(t, 2.1, 2.7))
    x0, y0 = (W - bw) // 2, int(H * 0.42 - bh / 2 - rise * 160)
    edge = bw * (1 - u)
    xs = np.arange(bw, dtype=np.float32)
    written = np.clip((xs - edge) / 26 + 0.5, 0, 1)[None, :]  # soft writing edge
    m = bm * written * fade
    glow = cv2.GaussianBlur(m, (0, 0), 14)
    sub = frame[y0:y0 + bh, x0:x0 + bw]
    over(sub, np.broadcast_to(GOLD_HI, sub.shape), np.clip(glow * 0.5, 0, 1))
    over(sub, gold_fill(bm), m)
    if 0 < u < 1:  # the pen point: a small bright spark where the ink is arriving
        col = bm[:, int(min(bw - 1, max(0, edge)))]
        ys = np.nonzero(col > 0.3)[0]
        py = int(ys.mean()) if len(ys) else bh // 2
        spark = radial(H, W, x0 + edge, y0 + py, 46) ** 2
        over(frame, np.broadcast_to(GOLD_HI, frame.shape), spark * 0.9)
    ia = ease(seg(t, 2.3, 2.9)) * (1 - ease(seg(t, 2.95, 3.2)))  # the couple's initials
    if ia > 0:
        ini = ctx["ini"]
        yi = int(H * 0.45 - ini.shape[0] / 2 + (1 - ia) * 40)
        sub = frame[yi:yi + ini.shape[0]]
        over(sub, np.broadcast_to(GOLD_HI, sub.shape), cv2.GaussianBlur(ini, (0, 0), 10) * 0.35 * ia)
        over(sub, gold_fill(ini), ini * ia)
    bloom = ease(seg(t, 2.95, 3.25)) * (1 - ease(seg(t, 3.25, 3.5)))  # soft light, then the first card
    frame = blend(frame, np.full_like(frame, 255) * 0.96, bloom * 0.85)
    return blend(frame, target, ease(seg(t, 3.15, 3.5)))


FUNCS = {"bismillah": bismillah, "hallcard": hallcard, "bluepetals": bluepetals, "envelope": envelope, "curtain": curtain, "shutters": shutters, "scroll": scroll, "jaali": jaali,
         "petals": petals, "lanterns": lanterns, "giftbox": giftbox, "golddust": golddust}


def render_opening(kind, target_png, out_mp4, initials, script_font, caps_font=None, fps="30000/1001", seconds=3.5):
    target = np.asarray(Image.open(target_png).convert("RGB").resize((W, H)), np.float32)
    fn = FUNCS[kind]
    ctx = {"initials": initials, "script": script_font, "caps": caps_font}
    rate = float(Fraction(fps))
    n = int(round(seconds * rate))
    wr = Writer(out_mp4, fps)
    try:
        for i in range(n):
            t = i / rate * (3.5 / seconds)
            wr.put(fn(t, 3.5, target, ctx))
        for _ in range(3):  # end exactly on the first card
            wr.put(target)
    finally:
        wr.close()
    return (n + 3) / rate
