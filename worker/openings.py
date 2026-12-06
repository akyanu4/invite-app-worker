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
KINDS = ["marblepanel", "haveli", "velvetbox", "bismillah", "hallcard", "bluepetals", "envelope", "curtain", "shutters", "scroll", "jaali", "petals", "lanterns", "giftbox", "golddust"]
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
# A black envelope with embossed gold roses and vines, sealed with a gold wax seal. The camera moves in to the
# seal, the seal cracks in two, the flap folds open and a cream card with a gold border slides out and fills
# the screen.
ENV_W, ENV_H = 980, 1320
ENV_X, ENV_Y = (W - ENV_W) // 2, 330
FLAP_D = 0.56  # how far down the closed flap reaches


def _emboss(mask, depth=2.0):
    """Gold relief for a mask (h, w): lit from the top left."""
    h = cv2.GaussianBlur(mask, (0, 0), depth)
    gy, gx = np.gradient(h)
    light = np.clip(0.8 - (gx + gy) * 16, 0.3, 1.6)
    rgb = gold_fill(mask) * light[..., None]
    rgb = rgb + np.clip(light - 1.1, 0, 1)[..., None] * 160  # bright foil glints
    return np.clip(rgb, 0, 255)


def _rose(m, cx, cy, r, ang=0.0):
    """A small rose: a spiral of petals, drawn into mask m."""
    cv2.circle(m, (int(cx), int(cy)), int(r * 0.95), 0.55, -1, cv2.LINE_AA)  # a raised petal body
    for k in range(6):
        rr = r * (1 - k * 0.15)
        a0 = ang + k * 70
        cv2.ellipse(m, (int(cx), int(cy)), (int(rr), int(rr * 0.82)), a0, 10, 250, 1.0, max(2, int(r / 7)),
                    cv2.LINE_AA)
    cv2.circle(m, (int(cx), int(cy)), max(2, int(r * 0.18)), 1.0, -1, cv2.LINE_AA)


def _vine(m, pts, rng, leaf=26, rose_every=3):
    """A curling stem through pts with leaves along it and roses at some of the points."""
    pts = np.array(pts, np.float32)
    curve = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        mid = (a + b) / 2 + np.array([-(b - a)[1], (b - a)[0]]) * 0.18 * (1 if i % 2 else -1)
        for u in np.linspace(0, 1, 18, endpoint=False):
            curve.append((1 - u) ** 2 * a + 2 * (1 - u) * u * mid + u ** 2 * b)
    curve.append(pts[-1])
    cv2.polylines(m, [np.array(curve, np.int32)], False, 1.0, 6, cv2.LINE_AA)
    for j in range(4, len(curve) - 2, 6):
        p, q = curve[j], curve[j + 1]
        ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) + (55 if j % 12 else -55)
        off = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))]) * leaf * 0.9
        c = p + off
        cv2.ellipse(m, (int(c[0]), int(c[1])), (leaf, int(leaf * 0.38)), ang, 0, 360, 1.0, -1, cv2.LINE_AA)
        cv2.line(m, (int(p[0]), int(p[1])), (int(c[0]), int(c[1])), 1.0, 2, cv2.LINE_AA)
    for i, p in enumerate(pts):
        if i % rose_every == 1:
            _rose(m, p[0], p[1], rng.uniform(42, 58), rng.uniform(0, 360))


def _black_paper(h, w, seed):
    rng = np.random.default_rng(seed)
    fine = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 0.8) * 7
    mott = cv2.resize(cv2.GaussianBlur(rng.normal(0, 1, (h // 16 + 1, w // 16 + 1)).astype(np.float32), (0, 0), 1.5),
                      (w, h)) * 6
    return np.clip(np.array([30, 28, 28], np.float32) + (fine + mott)[..., None], 0, 255)


def _envelope_layers(ctx):
    rng = np.random.default_rng(5)
    x0, y0, ew, eh = ENV_X, ENV_Y, ENV_W, ENV_H
    cx = x0 + ew // 2
    paper_black = _black_paper(H, W, 3)
    # the room: near-black with warm bokeh
    room = np.zeros((H, W, 3), np.float32) + np.array([14, 12, 12], np.float32)
    for _ in range(26):
        bx, by, br = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(20, 60)
        room += radial(H, W, bx, by, br)[..., None] * GOLD * rng.uniform(0.05, 0.2)
    ctx["room"] = room
    # the envelope's back, seen inside once the flap is open: cream lining with a faint gold pattern
    inside = paper(H, W, (232, 220, 196), 4, 5)
    ctx["inside"] = inside
    # gold decoration on the front: vines and roses across the corners and along the flap
    deco = np.zeros((H, W), np.float32)
    _vine(deco, [(x0 + 30, y0 + eh - 40), (x0 + 120, y0 + eh - 220), (x0 + 60, y0 + eh - 420),
                 (x0 + 190, y0 + eh - 560), (x0 + 130, y0 + eh - 700)], rng)
    _vine(deco, [(x0 + ew - 30, y0 + eh - 40), (x0 + ew - 140, y0 + eh - 200), (x0 + ew - 70, y0 + eh - 400),
                 (x0 + ew - 210, y0 + eh - 520), (x0 + ew - 120, y0 + eh - 680)], rng)
    _vine(deco, [(x0 + 220, y0 + eh - 30), (x0 + 380, y0 + eh - 120), (cx, y0 + eh - 60),
                 (x0 + ew - 380, y0 + eh - 120), (x0 + ew - 220, y0 + eh - 30)], rng, 22, 2)
    flap_deco = np.zeros((H, W), np.float32)
    _vine(flap_deco, [(x0 + 60, y0 + 50), (x0 + 220, y0 + 170), (x0 + 330, y0 + 360), (cx - 120, y0 + 520)],
          rng, 22, 2)
    _vine(flap_deco, [(x0 + ew - 60, y0 + 50), (x0 + ew - 220, y0 + 170), (x0 + ew - 330, y0 + 360),
                      (cx + 120, y0 + 520)], rng, 22, 2)
    _vine(flap_deco, [(cx - 300, y0 + 30), (cx - 120, y0 + 120), (cx, y0 + 60), (cx + 120, y0 + 120),
                      (cx + 300, y0 + 30)], rng, 20, 2)
    _vine(deco, [(x0 + 40, y0 + 330), (x0 + 150, y0 + 450), (x0 + 90, y0 + 600)], rng, 20, 2)
    _vine(deco, [(x0 + ew - 40, y0 + 330), (x0 + ew - 150, y0 + 450), (x0 + ew - 90, y0 + 600)], rng, 20, 2)
    apex = (cx, y0 + int(eh * FLAP_D))
    # front pocket: the two sides and the bottom
    pocket = np.zeros((H, W), np.float32)
    cv2.fillPoly(pocket, [np.array([[x0, y0 + eh], [x0, y0 + int(eh * 0.22)], [cx, y0 + int(eh * 0.62)],
                                    [x0 + ew, y0 + int(eh * 0.22)], [x0 + ew, y0 + eh]], np.int32)], 1.0)
    pocket = cv2.GaussianBlur(pocket, (0, 0), 0.8)
    fold = np.ones((H, W), np.float32)  # the fold lines, slightly lighter
    for a, b in (((x0, y0 + eh), (cx, y0 + int(eh * 0.62))), ((x0 + ew, y0 + eh), (cx, y0 + int(eh * 0.62)))):
        cv2.line(fold, a, b, 1.6, 3, cv2.LINE_AA)
    fold = cv2.GaussianBlur(fold, (0, 0), 2)
    front = paper_black * fold[..., None]
    dm = np.clip(deco * pocket, 0, 1)
    gold_deco = _emboss(dm)
    front = front * (1 - dm[..., None]) + gold_deco * dm[..., None]
    rim = cv2.morphologyEx((pocket > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8))
    rim = rim.astype(np.float32)
    front = front * (1 - rim[..., None]) + gold_fill(rim) * rim[..., None]
    ctx["pocket"] = (front, pocket)
    # the flap, closed (pointing down)
    flap = np.zeros((H, W), np.float32)
    cv2.fillPoly(flap, [np.array([[x0, y0], [x0 + ew, y0], apex], np.int32)], 1.0)
    flap = cv2.GaussianBlur(flap, (0, 0), 0.8)
    fm = np.clip(flap_deco * flap, 0, 1)
    fr = paper_black * 1.08
    fr = fr * (1 - fm[..., None]) + _emboss(fm) * fm[..., None]
    frim = cv2.morphologyEx((flap > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((7, 7), np.uint8))
    frim = frim.astype(np.float32)
    fr = fr * (1 - frim[..., None]) + gold_fill(frim) * frim[..., None]
    ctx["flap"] = (fr, flap)
    ctx["flap_in"] = paper(H, W, (240, 230, 208), 9, 5)  # the flap's inside, cream
    ctx["back"] = paper_black * 0.7
    ctx["apex"] = apex


def _gold_seal(ctx):
    """A glossy gold wax seal with a wavy edge and the couple's initials pressed into it. Returns RGBA."""
    s = 330
    ang = np.arctan2(*np.mgrid[-s / 2:s / 2:complex(s), -s / 2:s / 2:complex(s)][::-1])
    rr = np.hypot(*np.mgrid[-s / 2:s / 2:complex(s), -s / 2:s / 2:complex(s)])
    edge = s * 0.46 + np.sin(ang * 9) * 7 + np.sin(ang * 4 + 1) * 4  # a blobby wax edge
    m = np.clip((edge - rr) / 2.0, 0, 1).astype(np.float32)
    dome = np.clip(1 - (rr / (s * 0.5)) ** 2, 0, 1).astype(np.float32)
    ring = np.exp(-((rr - s * 0.36) / 4.5) ** 2).astype(np.float32)  # the pressed ring
    letters = text_mask(ctx["initials"], ctx["script"], 120, s, s)
    hgt = dome * 0.6 + m * 0.3 - ring * 0.25 - letters * 0.3  # pressed in: lower
    hgt = cv2.GaussianBlur(hgt.astype(np.float32), (0, 0), 1.6)
    gy, gx = np.gradient(hgt)
    light = np.clip(0.82 - (gx + gy) * 34, 0.25, 1.7)
    rgb = np.broadcast_to(np.array([214, 168, 80], np.float32), (s, s, 3)) * light[..., None]
    rgb = rgb + np.clip(light - 1.15, 0, 1)[..., None] * 200
    shade = cv2.GaussianBlur(m, (0, 0), 10)
    return np.dstack([np.clip(rgb, 0, 255), m]), shade


def _crack(s, seed=2):
    """The crack's x position on each row of the seal, a jagged line from top to bottom."""
    rng = np.random.default_rng(seed)
    knots = np.cumsum(rng.normal(0, 9, 9))
    knots -= knots.mean()
    xs = np.interp(np.arange(s), np.linspace(0, s - 1, 9), knots) + s / 2
    return xs.astype(np.float32)


def _paste(dst, rgba, x, y, alpha=1.0, angle=0.0):
    h, w = rgba.shape[:2]
    if angle:
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        rgba = cv2.warpAffine(rgba, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    xa, ya = int(x - w / 2), int(y - h / 2)
    xs, ys, xe, ye = max(0, xa), max(0, ya), min(W, xa + w), min(H, ya + h)
    if xe <= xs or ye <= ys:
        return
    sub = rgba[ys - ya:ye - ya, xs - xa:xe - xa]
    over(dst[ys:ye, xs:xe], sub[..., :3], sub[..., 3] * alpha)


def envelope(t, T, target, ctx):
    if "room" not in ctx:
        _envelope_layers(ctx)
        seal, shade = _gold_seal(ctx)
        s = seal.shape[0]
        cut = _crack(s)
        left = (np.arange(s)[None, :] < cut[:, None]).astype(np.float32)
        ctx["halves"] = (seal * np.dstack([np.ones((s, s, 3)), left]), seal * np.dstack([np.ones((s, s, 3)), 1 - left]))
        ctx["seal"], ctx["seal_shade"] = seal, shade
        line = np.zeros((s, s), np.float32)
        for y in range(s):
            line[y, int(np.clip(cut[y], 0, s - 1))] = 1
        ctx["crack_line"] = cv2.dilate(line, np.ones((3, 2), np.uint8)) * seal[..., 3]
        cw = int(ENV_W * 0.68)
        ch = int(cw * H / W)
        card = paper(ch, cw, (246, 238, 222), 12, 4)
        cv2.rectangle(card, (16, 16), (cw - 17, ch - 17), tuple(float(v) for v in GOLD), 4, cv2.LINE_AA)
        cv2.rectangle(card, (30, 30), (cw - 31, ch - 31), tuple(float(v) for v in GOLD), 1, cv2.LINE_AA)
        ini = text_mask(ctx["initials"], ctx["script"], 170, cw, 260)
        over(card[int(ch * 0.16):int(ch * 0.16) + 260], gold_fill(ini), ini)
        words = text_mask("Wedding Invitation", ctx["script"], 76, cw, 150)
        over(card[int(ch * 0.16) + 270:int(ch * 0.16) + 420],
             np.broadcast_to(np.array([120, 40, 52], np.float32), (150, cw, 3)), words)
        ctx["card"] = card
    x0, y0, ew, eh = ENV_X, ENV_Y, ENV_W, ENV_H
    cx = x0 + ew // 2
    ax, ay = ctx["apex"]
    frame = ctx["room"].copy()
    push = ease(seg(t, 0.0, 1.15))            # camera moves in to the seal
    back_out = ease(seg(t, 1.45, 2.05))       # ... and back out as the flap opens
    crack = seg(t, 1.0, 1.25)                 # the crack runs down the seal
    split = ease(seg(t, 1.2, 1.6))            # the halves come apart
    open_u = ease(seg(t, 1.45, 2.0))          # the flap folds up and leans back
    slide = ease(seg(t, 1.95, 2.8))           # the card rises ...
    drop = ease(seg(t, 2.15, 3.0))            # ... while the envelope drops away
    fill = ease(seg(t, 2.75, 3.4))            # the card fills the screen
    d = int(drop * 1250)

    def layer():
        return [np.zeros((H, W, 3), np.float32), np.zeros((H, W), np.float32)]

    def put(L, rgb, a):
        L[0] = L[0] * (1 - a[..., None]) + rgb * a[..., None]
        L[1] = L[1] + a * (1 - L[1])

    def show(L):  # the envelope's layers move down by d as it drops away
        rgb, a = L
        if d:
            rgb, a = np.roll(rgb, d, 0), np.roll(a, d, 0)
            rgb[:d], a[:d] = 0, 0
        over(frame, rgb, a)

    behind, front = layer(), layer()
    body = np.zeros((H, W), np.float32)
    cv2.rectangle(body, (x0, y0), (x0 + ew, y0 + eh), 1.0, -1)
    put(behind, np.zeros((H, W, 3), np.float32), cv2.GaussianBlur(np.roll(body, 26, 0), (0, 0), 24) * 0.7)
    put(behind, ctx["back"], body)
    if open_u > 0:
        lining = np.zeros((H, W), np.float32)
        cv2.rectangle(lining, (x0 + 18, y0 + 18), (x0 + ew - 18, y0 + int(eh * 0.7)), 1.0, -1)
        put(behind, ctx["inside"] * 0.82, lining * min(1.0, open_u * 2))
    fr, fm = ctx["flap"]
    k = 1 - 1.42 * open_u  # 1 closed .. about -0.4 open, leaning back
    kk = k if abs(k) > 0.02 else 0.02
    M = np.float32([[1, 0, 0], [0, kk, y0 * (1 - kk)]])
    fmask = cv2.warpAffine(fm, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    fimg = cv2.warpAffine(fr if k > 0 else ctx["flap_in"] * (0.78 + 0.3 * abs(k)), M, (W, H),
                          flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if k < 0:
        put(behind, fimg, fmask)  # open: stands behind the card
    front_img, pm = ctx["pocket"]
    put(front, front_img, pm)
    if k >= 0:
        put(front, np.zeros((H, W, 3), np.float32), cv2.GaussianBlur(np.roll(fmask, 12, 0), (0, 0), 10) * 0.5 * k)
        put(front, fimg, fmask)
    show(behind)
    # the card, between the back and the front pocket
    card = ctx["card"]
    ch, cw = card.shape[:2]
    card_top = int(y0 + 60 - slide * 380)
    if slide > 0 and fill <= 0:
        ys, ye = max(0, card_top), min(H, card_top + ch)
        frame[ys:ye, cx - cw // 2:cx - cw // 2 + cw] = card[ys - card_top:ye - card_top]
    show(front)
    # the seal: whole, then cracked, then in two halves that fall away
    seal = ctx["seal"]
    s = seal.shape[0]
    gone = ease(seg(t, 1.5, 1.95))
    ssx, ssy = ax, ay - 20
    if gone < 1:
        if split <= 0:
            _paste(frame, np.dstack([np.zeros((s, s, 3)), ctx["seal_shade"] * 0.8]), ssx + 8, ssy + 14)
            _paste(frame, seal, ssx, ssy)
            if crack > 0:  # a dark crack line growing downwards
                cl = ctx["crack_line"].copy()
                cl[int(s * crack):] = 0
                _paste(frame, np.dstack([np.broadcast_to(np.array([40, 26, 10], np.float32), (s, s, 3)), cl]),
                       ssx, ssy)
        else:
            lh, rh = ctx["halves"]
            dx, dy, rot = split * 46 + gone * 90, gone * 320, split * 9 + gone * 30
            _paste(frame, lh, ssx - dx, ssy + dy, 1 - gone, rot)
            _paste(frame, rh, ssx + dx, ssy + dy, 1 - gone, -rot)
    if 0 < split < 1:  # a flash of light as the seal breaks
        over(frame, np.broadcast_to(GOLD_HI, frame.shape), radial(H, W, ax, ay - 20, 260) ** 2 * (1 - split) * 0.7)
    # camera: in to the seal, back out, then up with the card
    z = 1 + 0.5 * push - 0.6 * back_out
    fx = blend(blend(W / 2, ax, push), W / 2, back_out)
    fy = blend(blend(H / 2, ay, push), H / 2, back_out) - slide * 380 * 0.0
    ccy = card_top + ch / 2
    fy = blend(fy, ccy, slide)
    zc = blend(z, W / cw * 0.92, slide)
    zc = blend(zc, W / cw, fill)
    M = np.float32([[zc, 0, W / 2 - fx * zc], [0, zc, H / 2 - fy * zc]])
    if fill > 0:  # the card itself, drawn on top so it can grow past the envelope
        cm = np.zeros((H, W), np.float32)
        ys, ye = max(0, card_top), min(H, card_top + ch)
        frame[ys:ye, cx - cw // 2:cx - cw // 2 + cw] = card[ys - card_top:ye - card_top]
    frame = cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if fill > 0:
        frame = blend(frame, target, ease(seg(t, 3.0, 3.45)))
    return frame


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


ENVELOPE_CLIP = Path(__file__).resolve().parent / "art" / "openings" / "envelope_black.mp4"
CLIP_SEAL = (238, 415, 30)  # the seal's centre and the radius of its plain middle, in the clip's own pixels
CLIP_SPEED = 0.8   # the filmed envelope plays a little slower than it was made
CLIP_CARD_TOP = 70          # where the card's top edge ends up in the clip's last frame


def _clip_frames(path):
    """The clip's frames scaled to fill 1080x1920 (cropped at the sides) and lightly sharpened."""
    cap = cv2.VideoCapture(str(path))
    rate = cap.get(cv2.CAP_PROP_FPS) or 24
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        h, w = f.shape[:2]
        sc = H / h
        f = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), (int(round(w * sc)), H), interpolation=cv2.INTER_LANCZOS4)
        x = (f.shape[1] - W) // 2
        f = f[:, x:x + W].astype(np.float32)
        f = np.clip(f * 1.6 - cv2.GaussianBlur(f, (0, 0), 2.2) * 0.6, 0, 255)
        frames.append(f)
    cap.release()
    return frames, rate, sc, x


def _track_card(path):
    """Where the blank card is in each frame of the clip (in the clip's own pixels): its top edge, centre and width.
    The top edge is found from the cream paper; the width grows as the camera moves in (read off the clip)."""
    cap = cv2.VideoCapture(str(path))
    tops = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        band = ((hsv[..., 2] > 185) & (hsv[..., 1] < 70))[:, 200:280].mean(1)
        tops.append(next((y for y in range(30, 700) if band[y:y + 12].min() > 0.9), np.nan))
    cap.release()
    tops = np.array(tops, np.float32)
    ok = ~np.isnan(tops)
    if ok.sum() < 2:
        return None
    idx = np.arange(len(tops))
    tops = np.interp(idx, idx[ok], tops[ok])
    tops = np.convolve(np.pad(tops, 3, mode="edge"), np.ones(7) / 7, mode="valid")  # steady, no jitter
    widths = np.interp(idx, CLIP_CARD_W[0], CLIP_CARD_W[1])
    return tops, widths


CLIP_CARD_W = ([64, 84, 104, 124], [438, 460, 490, 496])  # frame -> card width, measured on the clip
CLIP_CARD_CX = 239
NAMES_FROM, NAMES_TO = 78, 108  # clip frames over which the names are written


CAPS_FONT = [None]


def _names_art(names, script_font):
    """The couple's names in raised gold foil, laid out for a card 1000 px wide: groom, "&", bride.
    Returns (rgb, alpha, shadow, line spans) where each span is the alpha's x range and rows of one line."""
    lines = [(n, 190) for n in names[:1]] + ([("&", 110), (names[1], 190)] if len(names) > 1 else [])
    fonts = {}
    if len(names) > 2:  # "Daughter of" and under it, in brackets in plain capitals, her father's name
        w = names[2].split()
        caps = CAPS_FONT[0] or script_font
        if len(names[2]) > 18 and len(w) > 1:
            cut = min(range(1, len(w)), key=lambda i: abs(len(" ".join(w[:i])) - len(" ".join(w[i:]))))
            parts = ["(" + " ".join(w[:cut]), " ".join(w[cut:]) + ")"]
        else:
            parts = ["(" + names[2] + ")"]
        for t in parts:
            fonts[len(lines)] = caps
            lines.append((t.upper(), 104))  # big enough to read on a phone
    Wd = 1000
    masks = []
    for k, (text, size) in enumerate(lines):
        font = fonts.get(k, script_font)
        sz = size
        while sz > 30 and ImageFont.truetype(str(font), sz).getbbox(text)[2] > Wd * 0.84:
            sz -= 4
        masks.append(text_mask(text, font, sz, Wd, int(sz * (1.35 if k not in fonts else 2.3))))
    gap = -30
    Hd = sum(m.shape[0] for m in masks) + gap * (len(masks) - 1)
    alpha = np.zeros((Hd, Wd), np.float32)
    rows, y = [], 0
    for m in masks:
        alpha[y:y + m.shape[0]] = np.maximum(alpha[y:y + m.shape[0]], m)
        rows.append((y, y + m.shape[0], m))
        y += m.shape[0] + gap
    alpha = cv2.GaussianBlur(cv2.dilate(alpha, np.ones((5, 5), np.uint8)), (0, 0), 0.8)  # bolder strokes
    rows = [(y0, y1, cv2.dilate(m, np.ones((5, 5), np.uint8))) for y0, y1, m in rows]
    hgt = cv2.GaussianBlur(alpha, (0, 0), 2.6)
    gy, gx = np.gradient(hgt)
    light = np.clip(0.8 - (gx + gy) * 12, 0.4, 1.5)  # raised: lit on the top left edge
    base = np.broadcast_to(np.array([196, 146, 58], np.float32), alpha.shape + (3,))  # deep foil gold
    rgb = base * light[..., None] + np.clip(light - 1.1, 0, 1)[..., None] * np.array([255, 230, 160], np.float32)
    shadow = np.roll(np.roll(cv2.GaussianBlur(alpha, (0, 0), 4), 6, 0), 5, 1)
    return np.clip(rgb, 0, 255), alpha, shadow, rows


def _write_mask(rows, shape, u):
    """How much of the names is written at progress u (0..1): line by line, left to right, with a soft pen edge."""
    Hd, Wd = shape
    out = np.zeros((Hd, Wd), np.float32)
    weights = [3, 1, 3, 2, 2][:len(rows)]
    total = sum(weights)
    start = 0.0
    tip = None
    for (y0, y1, m), wgt in zip(rows, weights):
        a, b = start / total, (start + wgt) / total
        start += wgt
        v = min(1.0, max(0.0, (u - a) / (b - a)))
        if v <= 0:
            continue
        cols = np.nonzero(m.max(0) > 0.05)[0]
        if not len(cols):
            continue
        edge = cols[0] + (cols[-1] - cols[0] + 30) * v
        ramp = np.clip((edge - np.arange(Wd)) / 26, 0, 1)[None, :]
        out[y0:y1] = np.maximum(out[y0:y1], ramp)
        if 0 < v < 1:
            col = m[:, int(min(Wd - 1, edge))]
            ys = np.nonzero(col > 0.3)[0]
            tip = (edge, y0 + (ys.mean() if len(ys) else (y1 - y0) / 2))
    return out, tip


def envelope_clip(target, out_mp4, initials, script_font, fps, names=None):
    """The envelope from a filmed clip: the closed envelope waits a moment with the couple's initials pressed into
    the gold seal, then the clip plays (the seal cracks, the flap opens, a blank card rises), and the card grows
    into the first card of the invitation."""
    frames, src_rate, sc, xoff = _clip_frames(ENVELOPE_CLIP)
    sx, sy, sr = CLIP_SEAL[0] * sc - xoff, CLIP_SEAL[1] * sc, CLIP_SEAL[2] * sc
    S = int(sr * 2.2)
    fs = int(sr * 1.3)
    while fs > 12 and ImageFont.truetype(str(script_font), fs).getbbox(initials)[2] > sr * 1.75:
        fs -= 2  # keep the letters inside the plain middle of the seal
    ini = text_mask(initials, script_font, fs, S, S)
    ini = cv2.GaussianBlur(cv2.dilate(ini, np.ones((4, 4), np.uint8)), (0, 0), 0.7)  # bolder strokes
    hgt = cv2.GaussianBlur(ini, (0, 0), 1.2)
    gy, gx = np.gradient(hgt)
    light = np.clip(0.55 + (gx + gy) * 9, 0.2, 1.6)  # pressed in: lit on the lower right edge
    ink = np.broadcast_to(np.array([112, 76, 26], np.float32), (S, S, 3)) * light[..., None]
    ink = ink + np.clip(light - 1.0, 0, 1)[..., None] * 170  # bright rim where the light catches the edge
    rate = float(Fraction(fps))
    hold, rest, tail = 1.3, (1.3 if names else 0.0), 0.9
    speed = CLIP_SPEED
    clip_len = len(frames) / src_rate / speed
    total = hold + clip_len + rest + tail
    track = _track_card(ENVELOPE_CLIP) if names else None
    if track is not None:
        nrgb, nalpha, nshadow, nrows = _names_art(names, script_font)
    n = int(round(total * rate))
    wr = Writer(out_mp4, fps)
    x0, y0 = int(sx - S / 2), int(sy - S / 2)
    try:
        for i in range(n):
            t = i / rate
            if t < hold:
                f = frames[0].copy()
                a = ease(seg(t, 0.15, 0.7))
            elif t < hold + clip_len + rest:
                pos = min(len(frames) - 1.0, (t - hold) * src_rate * speed)  # played slower, frames blended
                k = int(pos)
                f = blend(frames[k], frames[min(k + 1, len(frames) - 1)], pos - k) if pos > k else frames[k].copy()
                a = 1 - ease(seg(t - hold, 0.05, 0.5))  # the letters go as the seal cracks
                if track is not None and k >= NAMES_FROM - 2:
                    f = _names_on_card(f, k, track, (nrgb, nalpha, nshadow, nrows), sc, xoff)
            else:
                u = ease(seg(t, hold + clip_len + rest, total))
                z = 1 + 0.18 * u
                cy = CLIP_CARD_TOP * sc
                M = np.float32([[z, 0, W / 2 * (1 - z)], [0, z, cy * (1 - z)]])
                last = frames[-1]
                if track is not None:
                    last = _names_on_card(last.copy(), len(frames) - 1, track, (nrgb, nalpha, nshadow, nrows), sc, xoff)
                f = cv2.warpAffine(last, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                f = blend(f, target, ease(seg(t, hold + clip_len + rest + 0.1, total)))
                a = 0
            if a > 0:
                sub = f[y0:y0 + S, x0:x0 + S]
                over(sub, ink[:sub.shape[0], :sub.shape[1]], (ini * a)[:sub.shape[0], :sub.shape[1]])
                if t < hold:  # a light sweeps across the seal
                    sweep = np.exp(-((np.arange(sub.shape[1]) - (seg(t, 0.4, 1.0) * 1.6 - 0.3) * sub.shape[1])
                                     / (sub.shape[1] * 0.12)) ** 2)[None, :]
                    over(sub, np.broadcast_to(GOLD_HI, sub.shape), (ini * sweep * 0.6 * a)[:sub.shape[0], :sub.shape[1]])
            wr.put(f)
        for _ in range(3):
            wr.put(target)
    finally:
        wr.close()
    return (n + 3) / rate


def _names_on_card(f, k, track, art, sc, xoff):
    """Draws the names, written up to this frame, in raised gold on the card; the envelope hides what it covers."""
    tops, widths = track
    nrgb, nalpha, nshadow, nrows = art
    u = ease(seg(k, NAMES_FROM, NAMES_TO))
    if u <= 0:
        return f
    reveal, tip = _write_mask(nrows, nalpha.shape, u)
    wpx = widths[k] * sc
    z = wpx / 1000
    room = wpx * 0.86  # the card's open face: below its gold border, above where the envelope covers it
    if nalpha.shape[0] * z > room:  # many lines (no bride's name: "Daughter of" and her father): a little smaller
        z = room / nalpha.shape[0]
    hh, ww = int(nalpha.shape[0] * z), int(nalpha.shape[1] * z)
    cx = CLIP_CARD_CX * sc - xoff
    cy = tops[k] * sc + wpx * 0.11 + hh / 2  # starts just under the card's top border, never across it
    cy = max(cy, tops[k] * sc + wpx * 0.44)  # a short block keeps its place in the upper middle
    x0, y0 = int(cx - ww / 2), int(cy - hh / 2)
    xs, ys, xe, ye = max(0, x0), max(0, y0), min(W, x0 + ww), min(H, y0 + hh)
    if xe <= xs or ye <= ys:
        return f
    def fit(a):
        return cv2.resize(a, (ww, hh), interpolation=cv2.INTER_AREA)[ys - y0:ye - y0, xs - x0:xe - x0]
    sub = f[ys:ye, xs:xe]
    hsv = cv2.cvtColor(np.clip(sub, 0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV)
    paper_m = cv2.GaussianBlur(((hsv[..., 2] > 175) & (hsv[..., 1] < 80)).astype(np.float32), (0, 0), 1.2)
    r = fit(reveal)
    over(sub, np.zeros_like(sub), fit(nshadow) * r * paper_m * 0.28)
    over(sub, fit(nrgb), np.clip(fit(nalpha) * r * paper_m, 0, 1))
    if tip is not None:  # a little glint where the gold is being written
        gx, gy = x0 + tip[0] * z, y0 + tip[1] * z
        over(f, np.broadcast_to(GOLD_HI, f.shape), radial(H, W, gx, gy, 34) ** 2 * 0.8)
    return f


# --------------------------------------------------------------------------- filmed openings
# Openings made from a filmed clip (art/openings/<file>). Each clip starts on something plain where the couple's
# initials go (a gold medallion, a plaque), and ends on a blank card where their names are written.
#   fit:     "fill" (a portrait clip fills the screen) or "band" (a landscape clip across the middle, with a soft
#            blurred copy of itself above and below)
#   plate:   (x, y, w, h) of the plain gold area in the clip's first frame, in the clip's own pixels
#   plate_until: clip seconds after which the plate moves (the lid opens): the initials are gone by then
#   squash:  how flat the initials look on the plate (seen at an angle)
#   card:    (x, y, w, h) of the blank card in the clip's last frame
FILMED = {
    "velvetbox": {"file": "velvet_box.mp4", "fit": "band", "plate": (338, 128, 150, 52), "plate_until": 1.7,
                  "squash": 0.42, "card": (88, 44, 646, 404), "speed": 0.85, "zoom": 1.3},
}


def _filmed_frames(path, fit, zoom=1.0):
    cap = cv2.VideoCapture(str(path))
    rate = cap.get(cv2.CAP_PROP_FPS) or 24
    raw = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        raw.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release()
    h, w = raw[0].shape[:2]
    cut = int((w - w / zoom) / 2) if fit == "band" else 0  # trim the sides so the subject is bigger
    if cut:
        raw = [f[:, cut:w - cut] for f in raw]
    h, w = raw[0].shape[:2]
    if fit == "band":
        sc = W / w
        bh = int(round(h * sc))
        top = (H - bh) // 2
        feather = np.clip(np.minimum(np.arange(bh), bh - 1 - np.arange(bh)) / 60, 0, 1).astype(np.float32)[:, None]
    else:
        sc = H / h
        top = 0
    out = []
    for f in raw:
        f = f.astype(np.float32)
        if fit == "band":
            fg = cv2.resize(f, (W, bh), interpolation=cv2.INTER_LANCZOS4)
            fg = np.clip(fg * 1.5 - cv2.GaussianBlur(fg, (0, 0), 2.0) * 0.5, 0, 255)
            bs = H / h  # behind: the same frame, big, blurred and a little darker
            big = cv2.resize(f, (int(w * bs), H), interpolation=cv2.INTER_LINEAR)
            x = (big.shape[1] - W) // 2
            bg = cv2.GaussianBlur(big[:, x:x + W], (0, 0), 60) * 0.45
            bg = bg * (0.6 + 0.4 * radial(H, W, W / 2, H / 2, H * 0.62)[..., None])  # darker towards the edges
            frame = bg.copy()
            frame[top:top + bh] = bg[top:top + bh] * (1 - feather[..., None]) + fg * feather[..., None]
        else:
            ww = int(round(w * sc))
            big = cv2.resize(f, (ww, H), interpolation=cv2.INTER_LANCZOS4)
            x = (ww - W) // 2
            frame = np.clip(big[:, x:x + W] * 1.5 - cv2.GaussianBlur(big[:, x:x + W], (0, 0), 2.0) * 0.5, 0, 255)
        out.append(frame)
    to_screen = (lambda px, py: ((px - cut) * sc, top + py * sc)) if fit == "band" else \
        (lambda px, py: (px * sc - (int(round(w * sc)) - W) // 2, py * sc))
    return out, raw, rate, sc, to_screen


def _track_plate(raw, plate):
    """The gold plate's box in each frame until it can't be found (the lid opens): follows its gold colour."""
    x, y, w, h = plate
    boxes = []
    for f in raw:
        hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV)
        gold = ((hsv[..., 0] > 10) & (hsv[..., 0] < 35) & (hsv[..., 1] > 90) & (hsv[..., 2] > 120)).astype(np.uint8)
        x0, y0 = max(0, x - w // 2), max(0, y - h)
        sub = gold[y0:y + 2 * h, x0:x + w + w // 2]
        n, lab, st, cen = cv2.connectedComponentsWithStats(sub)
        best = max(range(1, n), key=lambda i: st[i, 4], default=None)
        if best is None or st[best, 4] < 0.5 * w * h * 0.78:
            boxes.append(None)
            continue
        bx, by, bw, bh = st[best, :4]
        x, y, w, h = int(bx + x0), int(by + y0), int(bw), int(bh)
        boxes.append((x, y, w, h))
    return boxes


def filmed_opening(kind, target, out_mp4, initials, script_font, fps, names=None):
    cfg = FILMED[kind]
    path = Path(__file__).resolve().parent / "art" / "openings" / cfg["file"]
    frames, raw, src_rate, sc, to_screen = _filmed_frames(path, cfg["fit"], cfg.get("zoom", 1.0))
    cut = int((raw[0].shape[1] * cfg.get("zoom", 1.0) - raw[0].shape[1]) / 2) if cfg["fit"] == "band" else 0
    px, py, pw, ph = cfg["plate"]
    boxes = _track_plate(raw, (px - cut, py, pw, ph))
    boxes = [None if b is None else (b[0] + cut, b[1], b[2], b[3]) for b in boxes]
    speed = cfg.get("speed", 1.0)
    rate = float(Fraction(fps))
    hold, rest, tail = 1.3, (1.6 if names else 0.4), 0.9
    clip_len = len(frames) / src_rate / speed
    total = hold + clip_len + rest + tail
    # the initials, pressed into the plate
    _, _, pw0, ph0 = cfg["plate"]
    S = int(pw0 * sc)
    fs = int(S * 0.55)
    while fs > 12 and ImageFont.truetype(str(script_font), fs).getbbox(initials)[2] > S * 0.78:
        fs -= 2
    ini = text_mask(initials, script_font, fs, S, S)
    ini = cv2.GaussianBlur(cv2.dilate(ini, np.ones((4, 4), np.uint8)), (0, 0), 0.7)
    gy, gx = np.gradient(cv2.GaussianBlur(ini, (0, 0), 1.2))
    light = np.clip(0.55 + (gx + gy) * 9, 0.2, 1.6)
    ink = np.broadcast_to(np.array([112, 76, 26], np.float32), (S, S, 3)) * light[..., None]
    ink = ink + np.clip(light - 1.0, 0, 1)[..., None] * 170
    # the names, for the card in the last frame
    cx0, cy0, cw0, ch0 = cfg["card"]
    (cxa, cya), (cxb, cyb) = to_screen(cx0, cy0), to_screen(cx0 + cw0, cy0 + ch0)
    art = _names_art(names, script_font) if names else None
    n = int(round(total * rate))
    wr = Writer(out_mp4, fps)
    try:
        for i in range(n):
            t = i / rate
            pos = min(len(frames) - 1.0, max(0.0, (t - hold) * src_rate * speed))
            k = int(pos)
            f = blend(frames[k], frames[min(k + 1, len(frames) - 1)], pos - k) if pos > k else frames[k].copy()
            # initials on the plate, until the lid starts to move
            a = ease(seg(t, 0.2, 0.8)) * (1 - ease(seg(t - hold, cfg["plate_until"] - 0.35, cfg["plate_until"])))
            box = boxes[k] if k < len(boxes) else None
            if a > 0 and box is not None:
                bx, by, bw, bh = box
                (sx, sy), _ = to_screen(bx + bw / 2, by + bh / 2), None
                pw = max(4, int(bw * sc * 0.9))
                ph = max(4, int(pw * cfg.get("squash", 1.0)))
                m = cv2.resize(ini, (pw, ph), interpolation=cv2.INTER_AREA)
                rgb = cv2.resize(ink, (pw, ph), interpolation=cv2.INTER_AREA)
                x0, y0 = int(sx - pw / 2), int(sy - ph / 2)
                if 0 <= x0 and 0 <= y0 and x0 + pw <= W and y0 + ph <= H:
                    over(f[y0:y0 + ph, x0:x0 + pw], rgb, m * a)
            # the names written on the card once it is still
            if art is not None and t >= hold + clip_len:
                f = _names_on_rect(f, art, (cxa, cya, cxb - cxa, cyb - cya),
                                   ease(seg(t, hold + clip_len, hold + clip_len + rest * 0.75)))
            # then the card fills the screen and becomes the first card
            u = ease(seg(t, hold + clip_len + rest, total))
            if u > 0:
                ccx, ccy = (cxa + cxb) / 2, (cya + cyb) / 2
                z = blend(1.0, max(W / (cxb - cxa), 1.0) * 1.08, u)
                M = np.float32([[z, 0, W / 2 - ccx * z], [0, z, H / 2 - ccy * z]])
                f = cv2.warpAffine(f, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                f = blend(f, target, ease(seg(t, hold + clip_len + rest + 0.15, total)))
            wr.put(f)
        for _ in range(3):
            wr.put(target)
    finally:
        wr.close()
    return (n + 3) / rate


def _tight(art, pad=12):
    """The names art cut to the width the names actually use, so short names can be drawn large."""
    nrgb, nalpha, nshadow, nrows = art
    cols = np.where(nalpha.max(0) > 0.05)[0]
    if not len(cols):
        return art
    x0, x1 = max(0, cols[0] - pad), min(nalpha.shape[1], cols[-1] + pad + 1)
    return (nrgb[:, x0:x1], nalpha[:, x0:x1], nshadow[:, x0:x1], [(a, b, m[:, x0:x1]) for a, b, m in nrows])


def _names_on_rect(f, art, rect, u, fill=0.8):
    """The names written (up to progress u) in raised gold, centred in a still card's rectangle.
    fill: the share of the rectangle's width the (1000 px wide) names art may take."""
    if u <= 0:
        return f
    nrgb, nalpha, nshadow, nrows = art
    x, y, w, h = rect
    z = min(w * fill / nalpha.shape[1], h * 0.78 / nalpha.shape[0])
    ww, hh = int(nalpha.shape[1] * z), int(nalpha.shape[0] * z)
    x0, y0 = int(x + (w - ww) / 2), int(y + (h - hh) / 2)
    reveal, tip = _write_mask(nrows, nalpha.shape, u)
    def fit(a):
        return cv2.resize(a, (ww, hh), interpolation=cv2.INTER_AREA)
    sub = f[y0:y0 + hh, x0:x0 + ww]
    r = fit(reveal)
    over(sub, np.zeros_like(sub), fit(nshadow) * r * 0.28)
    over(sub, fit(nrgb), np.clip(fit(nalpha) * r, 0, 1))
    if tip is not None:
        over(f, np.broadcast_to(GOLD_HI, f.shape), radial(H, W, x0 + tip[0] * z, y0 + tip[1] * z, 30) ** 2 * 0.8)
    return f


# --------------------------------------------------------------------------- haveli doors (from a still picture)
HAVELI = Path(__file__).resolve().parent / "art" / "openings" / "haveli_doors.jpg"
HAVELI_DOOR = (192, 648, 936, 1851)   # the two wooden leaves, in 1080x1920 pixels
HAVELI_SEAM = 567
HAVELI_PLAQUE = (393, 1125, 735, 1308)
HALL_BOARD = (307, 1110, 772, 1545)   # the easel's empty board in the palace hall picture


def _haveli_layers():
    img = np.asarray(Image.open(HAVELI).convert("RGB").resize((W, H)), np.float32)
    x0, y0, x1, y1 = HAVELI_DOOR
    hsv = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_RGB2HSV)
    wood = ((hsv[..., 2] < 150) & (hsv[..., 1] > 60)).astype(np.uint8)
    wood[:y0 - 20], wood[y1 + 20:], wood[:, :x0 - 20], wood[:, x1 + 20:] = 0, 0, 0, 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(wood)
    big = 1 + int(np.argmax(st[1:, 4]))
    door = (lab == big).astype(np.uint8)
    cnts, _ = cv2.findContours(door, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    door = np.zeros_like(door)
    cv2.drawContours(door, cnts, -1, 1, -1)  # studs and the plaque inside count as door
    door = cv2.GaussianBlur(door.astype(np.float32), (0, 0), 1.2)
    return img, door


def haveli_opening(target, out_mp4, initials, script_font, fps, names=None):
    """Carved haveli doors: the initials appear on the brass plaque, the doors swing open with warm light, and the
    camera moves through into the palace hall, to the card on the easel, where the names are written in gold."""
    img, door = _haveli_layers()
    hall = np.asarray(Image.open(PAINTED_HALL).convert("RGB").resize((W, H)), np.float32) \
        if PAINTED_HALL.exists() else _hall()
    x0, y0, x1, y1 = HAVELI_DOOR
    frame_layer = (img, 1 - door)  # the marble around the doors stays in front
    # the hall seen through the doorway: fitted to the opening's width
    s = (x1 - x0) / W
    hx, hy = x0, y0 - 120
    A = np.float32([[s, 0, hx], [0, s, hy]])
    # initials on the plaque
    px0, py0, px1, py1 = HAVELI_PLAQUE
    pw, ph = px1 - px0, py1 - py0
    fs = int(ph * 0.75)
    while fs > 12 and ImageFont.truetype(str(script_font), fs).getbbox(initials)[2] > pw * 0.8:
        fs -= 2
    ini = text_mask(initials, script_font, fs, pw, ph)
    gy, gx = np.gradient(cv2.GaussianBlur(ini, (0, 0), 1.2))
    light = np.clip(0.55 + (gx + gy) * 9, 0.2, 1.6)
    ink = np.broadcast_to(np.array([96, 64, 22], np.float32), (ph, pw, 3)) * light[..., None]
    ink = ink + np.clip(light - 1.0, 0, 1)[..., None] * 160
    plaque_ink = (ink, cv2.GaussianBlur(cv2.dilate(ini, np.ones((3, 3), np.uint8)), (0, 0), 0.6))
    art = _names_art(names, script_font) if names else None
    bx0, by0, bx1, by1 = HALL_BOARD
    board_world = (hx + bx0 * s, hy + by0 * s, (bx1 - bx0) * s, (by1 - by0) * s)
    door_c = ((x0 + x1) / 2, (y0 + y1) / 2)
    board_c = (board_world[0] + board_world[2] / 2, board_world[1] + board_world[3] / 2)
    z_door = 1.62
    z_board = W / board_world[2] * 0.92

    T_OPEN, T_IN, T_BOARD, T_WRITE, T_END = (1.8, 4.3), (3.6, 5.9), (5.7, 7.5), (7.1, 8.7), 9.7
    rate = float(Fraction(fps))
    n = int(round(T_END * rate))
    wr = Writer(out_mp4, fps)
    try:
        for i in range(n):
            t = i / rate
            th = math.radians(80) * ease(seg(t, *T_OPEN))
            # camera: a slow push, through the doorway, then to the easel
            u1, u2 = ease(seg(t, *T_IN)), ease(seg(t, *T_BOARD))
            z = blend(blend(1.0 + 0.04 * seg(t, 0, 1.8), z_door, u1), z_board, u2)
            fx = blend(blend(W / 2, door_c[0], u1), board_c[0], u2)
            fy = blend(blend(H / 2, door_c[1], u1), board_c[1], u2)
            C = np.float32([[z, 0, W / 2 - fx * z], [0, z, H / 2 - fy * z]])
            CA = np.float32([[z * s, 0, W / 2 - fx * z + z * hx], [0, z * s, H / 2 - fy * z + z * hy]])
            f = cv2.warpAffine(hall, CA, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            # initials on the plaque (part of the leaves), gone before the doors part
            a = ease(seg(t, 0.2, 0.8)) * (1 - ease(seg(t, 1.5, 1.8)))
            leaf_src = img
            if a > 0:
                leaf_src = img.copy()
                over(leaf_src[py0:py1, px0:px1], plaque_ink[0], plaque_ink[1] * a)
            glow = 0.6 * math.sin(math.pi * min(1.0, seg(t, *T_OPEN) * 1.2)) if th > 0 else 0
            # the two leaves, each turning on its outer hinge, away from us
            if th < math.radians(89):
                lay = np.zeros((H, W, 3), np.float32)
                la = np.zeros((H, W), np.float32)
                for side in (0, 1):
                    xa, xb = (x0, HAVELI_SEAM) if side == 0 else (HAVELI_SEAM, x1)
                    lw = xb - xa
                    sq = 1 / (1 + 0.55 * math.sin(th))  # the far edge looks shorter
                    cy = (y0 + y1) / 2
                    if side == 0:
                        dst = [[xa, y0], [xa + lw * math.cos(th), cy + (y0 - cy) * sq],
                               [xa + lw * math.cos(th), cy + (y1 - cy) * sq], [xa, y1]]
                    else:
                        dst = [[xb - lw * math.cos(th), cy + (y0 - cy) * sq], [xb, y0], [xb, y1],
                               [xb - lw * math.cos(th), cy + (y1 - cy) * sq]]
                    srcq = np.float32([[xa, y0], [xb, y0], [xb, y1], [xa, y1]])
                    P = cv2.getPerspectiveTransform(srcq, np.float32(dst))
                    leaf = np.zeros((H, W), np.float32)
                    leaf[y0 - 30:y1 + 30, xa:xb] = door[y0 - 30:y1 + 30, xa:xb]
                    m = cv2.warpPerspective(leaf, P, (W, H), flags=cv2.INTER_LINEAR)
                    c = cv2.warpPerspective(leaf_src, P, (W, H), flags=cv2.INTER_LINEAR) * (1 - 0.5 * math.sin(th))
                    lay = lay * (1 - m[..., None]) + c * m[..., None]
                    la = la + m * (1 - la)
                over(f, cv2.warpAffine(lay, C, (W, H)), cv2.warpAffine(la, C, (W, H)))
            # warm light pouring through the opening
            if glow > 0:
                g = cv2.warpAffine(door, C, (W, H)) * glow
                over(f, np.broadcast_to(np.array([255, 226, 170], np.float32), f.shape), cv2.GaussianBlur(g, (0, 0), 30) * 0.7)
            over(f, cv2.warpAffine(img, C, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE),
                 cv2.warpAffine(frame_layer[1], C, (W, H), borderValue=1.0))
            # the names on the easel's card, then the card becomes the first card
            if art is not None and t >= T_WRITE[0]:
                bw = board_world
                p0 = (C @ np.array([bw[0], bw[1], 1]))
                p1 = (C @ np.array([bw[0] + bw[2], bw[1] + bw[3], 1]))
                f = _names_on_rect(f, art, (p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1]), ease(seg(t, *T_WRITE)))
            u = ease(seg(t, T_WRITE[1] + 0.3, T_END))
            if u > 0:
                f = blend(f, target, u)
            wr.put(f)
        for _ in range(3):
            wr.put(target)
    finally:
        wr.close()
    return (n + 3) / rate


# --------------------------------------------------------------------------- marble panel (from a still picture)
MARBLE = Path(__file__).resolve().parent / "art" / "openings" / "marble_panel.jpg"
MARBLE_CLIP = Path(__file__).resolve().parent / "art" / "openings" / "marble_panel.mp4"
MARBLE_PLAIN = (322, 360, 765, 1305)   # the panel's plain middle, in 1080x1920 pixels
MARBLE_CROP = (217, 254, 867, 1410)    # where the camera ends: the first card's own background is this crop


def marble_opening(target, out_mp4, initials, script_font, fps, names=None):
    """A white marble jali panel in a Mughal courtyard: a light sweeps across it, the couple's names are written in
    gold on its plain middle, then the camera moves in until the panel's middle fills the screen and becomes the
    first card."""
    img = np.asarray(Image.open(MARBLE).convert("RGB").resize((W, H)), np.float32)
    clip = []  # the filmed version (doves land on the panel, roses grow), if installed
    if MARBLE_CLIP.exists():
        cap = cv2.VideoCapture(str(MARBLE_CLIP))
        crate = cap.get(cv2.CAP_PROP_FPS) or 24
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            fr = cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB), (W, H), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
            clip.append(np.clip(fr * 1.4 - cv2.GaussianBlur(fr, (0, 0), 2.0) * 0.4, 0, 255))
        cap.release()
    art = _tight(_names_art(names or [initials], script_font))
    cx0, cy0, cx1, cy1 = MARBLE_CROP
    z_end = W / (cx1 - cx0)
    c_end = ((cx0 + cx1) / 2, (cy0 + cy1) / 2)
    px0, py0, px1, py1 = MARBLE_PLAIN
    T_WRITE, T_PUSH, T_END = (1.0, 3.0), (3.6, 5.8), 6.6
    if clip:  # the doves land first, then the names, then the camera moves in
        lead = len(clip) / crate - 1.2
        T_WRITE, T_PUSH, T_END = (lead, lead + 2.0), (lead + 2.6, lead + 4.8), lead + 5.6
    rate = float(Fraction(fps))
    n = int(round(T_END * rate))
    wr = Writer(out_mp4, fps)
    try:
        for i in range(n):
            t = i / rate
            f = clip[min(len(clip) - 1, int(t * crate))].copy() if clip else img.copy()
            # a soft light passing over the marble
            sweep = seg(t, T_WRITE[0] - 1.2, T_WRITE[0] + 0.2)
            if 0 < sweep < 1:
                xs = np.arange(W, dtype=np.float32)[None, :]
                ys = np.arange(H, dtype=np.float32)[:, None]
                band = np.exp(-(((xs - ys * 0.35) - (sweep * 1700 - 500)) / 90) ** 2)
                m = np.zeros((H, W), np.float32)
                m[py0 - 60:py1 + 60, px0 - 60:px1 + 60] = 1
                over(f, np.broadcast_to(np.array([255, 250, 236], np.float32), f.shape), band * m * 0.35)
            # the names, written in gold on the plain middle; they fade as the camera reaches the first card
            fade = 1 - ease(seg(t, T_PUSH[1] - 0.5, T_PUSH[1] + 0.2))
            if t >= T_WRITE[0] and fade > 0:
                g = _names_on_rect(f.copy(), art, (px0 - 10, py0 + 60, px1 - px0 + 20, py1 - py0 - 160),
                                   ease(seg(t, *T_WRITE)), fill=0.9)  # names large: across the panel's plain middle
                f = blend(f, g, fade)
            u = ease(seg(t, *T_PUSH))
            z = blend(1.0 + 0.04 * seg(t, 0, T_PUSH[0]), z_end, u)
            fx, fy = blend(W / 2, c_end[0], u), blend(H / 2, c_end[1], u)
            M = np.float32([[z, 0, W / 2 - fx * z], [0, z, H / 2 - fy * z]])
            f = cv2.warpAffine(f, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            f = blend(f, target, ease(seg(t, T_PUSH[1] - 0.2, T_END)))
            wr.put(f)
        for _ in range(3):
            wr.put(target)
    finally:
        wr.close()
    return (n + 3) / rate


OWN = {"haveli": haveli_opening, "marblepanel": marble_opening}  # openings drawn from a still picture, with their own timing


SECONDS = {"envelope": 6.0}  # openings that play slower than the usual 3.5 seconds


def render_opening(kind, target_png, out_mp4, initials, script_font, caps_font=None, fps="30000/1001", seconds=3.5,
                   names=None):
    target = np.asarray(Image.open(target_png).convert("RGB").resize((W, H)), np.float32)
    CAPS_FONT[0] = caps_font  # for a parent's name written under the names
    if kind == "envelope" and ENVELOPE_CLIP.exists():  # the filmed black and gold envelope
        return envelope_clip(target, out_mp4, initials, script_font, fps, names)
    if kind in FILMED:
        return filmed_opening(kind, target, out_mp4, initials, script_font, fps, names)
    if kind in OWN:
        return OWN[kind](target, out_mp4, initials, script_font, fps, names)
    seconds = SECONDS.get(kind, seconds)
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
