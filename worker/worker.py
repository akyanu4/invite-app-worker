#!/usr/bin/env python3
"""
Invitation video worker.

Takes a job (JSON) describing the names/events - or a photo of a printed card -
renders an animated invitation video from a template, and returns an MP4.

Modes
  python worker.py run jobs/sample_job.json           # render one local job file
  python worker.py watch-folder jobs/inbox            # render every *.json dropped in a folder
  python worker.py watch-cloudinary                   # poll Cloudinary for new jobs (see README)
  python worker.py publish-templates                  # update the list of designs the app shows

Requires: Python 3.10+, ffmpeg on PATH, packages in requirements.txt.
"""
import argparse, itertools, json, math, os, re, shutil, subprocess, sys, tempfile, time, traceback, urllib.request
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openings  # noqa: E402  (the animated openings: envelope, curtain, ...)

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "fonts"
TEMPLATES = ROOT / "templates"
OUTPUT = ROOT / "output"

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass


# Let .env point at FFmpeg when it isn't on PATH (e.g. when started by Task Scheduler)
if os.environ.get("FFMPEG_DIR"):
    os.environ["PATH"] = os.environ["FFMPEG_DIR"] + os.pathsep + os.environ.get("PATH", "")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# --------------------------------------------------------------------------- gold text
# light-to-medium weights for the variable fonts (never bold): refined, but never too thin to read
FONT_WEIGHTS = {"CormorantGaramond-VF.ttf": 500, "EBGaramond-VF.ttf": 450, "Playfair-VF.ttf": 400,
                "Cinzel-VF.ttf": 400, "Montserrat-VF.ttf": 400, "MontserratLight-VF.ttf": 300, "Lora-VF.ttf": 400,
                "NotoNastaliqUrdu-VF.ttf": 400, "LibreBaskerville-VF.ttf": 400, "NotoNaskhArabic-VF.ttf": 400}
# letter spacing (share of the size) for lines in capitals: headings and labels breathe
FONT_TRACKING = {"LibreBaskerville-VF.ttf": 0.06, "Lato-Regular.ttf": 0.08, "Lato-Light.ttf": 0.1,
                 "Cinzel-VF.ttf": 0.10, "CormorantGaramond-VF.ttf": 0.08, "MontserratLight-VF.ttf": 0.16,
                 "Montserrat-VF.ttf": 0.06, "EBGaramond-VF.ttf": 0.05, "Playfair-VF.ttf": 0.05}
_font_cache = {}


MIN_CAP_PX = int(os.environ.get("INVITE_MIN_CAP", "36"))  # capitals at least this tall on the 1080x1920 card


def _min_readable(fp, size, kind, more=1.0):
    """Guests read the cards on a phone: a line whose capital letters would be shorter than MIN_CAP_PX (a script's
    a quarter taller) is drawn bigger, up to 1.6 times its design size."""
    try:
        bb = _font(fp, size).getbbox("H")
        cap = bb[3] - bb[1]
    except Exception:
        return size
    need = MIN_CAP_PX * (1.25 if kind == "script" else 1.0) * more  # the hosts, hall and date: bigger still
    if 0 < cap < need:
        return min(int(size * 1.6), int(math.ceil(size * need / cap)))
    return size


def _font(path, size):
    key = (str(path), size)
    f = _font_cache.get(key)
    if f is None:
        urdu = "Nastaliq" in str(path)
        # a copy of the font with full-height (lining) numbers, so '11' and '13' in a date stand as tall as
        # the capitals (tools/lining_figures.py); the design keeps naming the original file
        ln = Path(str(path).replace("-VF.ttf", "-LN.ttf"))
        src = str(ln) if ln != Path(str(path)) and ln.exists() else str(path)
        if urdu and features.check("raqm"):  # joined, properly shaped Urdu letters
            f = ImageFont.truetype(src, size, layout_engine=ImageFont.Layout.RAQM)
        else:
            f = ImageFont.truetype(src, size)
        w = FONT_WEIGHTS.get(Path(str(path)).name)
        if w and size < 36 and w < 500:
            w += 60  # very small lines a touch firmer, so they never look thin (still regular, never bold)
        elif w and size < 40 and "Cormorant" in str(path):
            w = 550  # Cormorant is fine-drawn: medium at small sizes
        if w:
            try:
                f.set_variation_by_axes([w])
            except Exception:
                pass
        _font_cache[key] = f
    return f


def _tracking(font_path, text):
    """Letter spacing for this line: only lines written in capitals get it."""
    letters = [c for c in text if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) < 0.8 * len(letters):
        return 0.0
    if max(len(l) for l in text.split("\n")) > 24:
        return 0.0  # long lines (an address, a date with the Hijri date) keep their size instead
    return FONT_TRACKING.get(Path(str(font_path)).name, 0.0)


def _tbox(text, f, size, trk):
    """Bounding box of (multi-line, centred) text with letter spacing trk (share of size)."""
    if not trk:
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        return d.multiline_textbbox((0, 0), text, font=f, align="center", spacing=size // 4) if "\n" in text \
            else f.getbbox(text)
    lines = text.split("\n")
    w = max(_line_w(l, f, size, trk) for l in lines)
    asc, desc = f.getmetrics()
    top = min(f.getbbox(l)[1] for l in lines if l) if any(lines) else 0
    h = (len(lines) - 1) * (asc + desc + size // 4) + max(f.getbbox(lines[-1] or "A")[3], 1)
    return (0, top, int(w), int(h))


def _line_w(line, f, size, trk):
    return sum(f.getlength(c) for c in line) + trk * size * max(0, len(line) - 1)


def _draw_tracked(img, xy, text, f, size, trk):
    d = ImageDraw.Draw(img)
    x0, y = xy
    W = max(_line_w(l, f, size, trk) for l in text.split("\n"))
    asc, desc = f.getmetrics()
    for line in text.split("\n"):
        x = x0 + (W - _line_w(line, f, size, trk)) / 2
        for c in line:
            d.text((x, y), c, font=f, fill=255)
            x += f.getlength(c) + trk * size
        y += asc + desc + size // 4


def _stylize(A, ext=3):
    """A: alpha 0..1 (h, w). Returns RGBA float32 with gold gradient, bevel, extrusion, shadow."""
    h, w = A.shape
    ys = np.nonzero(A.max(1) > 0.1)[0]
    y0, y1 = (ys.min(), ys.max()) if len(ys) else (0, h)
    t = np.clip((np.arange(h) - y0) / max(1, y1 - y0), 0, 1)[:, None, None]
    c1, c2, c3 = np.array([252, 232, 165]), np.array([196, 150, 62]), np.array([238, 205, 122])
    grad = np.where(t < 0.5, c1 + (c2 - c1) * (t / 0.5), c2 + (c3 - c2) * ((t - 0.5) / 0.5))
    grad = np.broadcast_to(grad, (h, w, 3)).astype(np.float32)
    Ab = cv2.GaussianBlur(A, (0, 0), 1.6)
    gx = cv2.Sobel(Ab, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(Ab, cv2.CV_32F, 0, 1, ksize=3)
    light = np.clip((gx * 0.6 + gy * 0.8) * 1.6, -1, 1)
    face = np.clip(grad + light[..., None] * (70 if ext else 32), 0, 255)
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = (95, 85, 75)
    out[..., 3] = cv2.GaussianBlur(np.roll(np.roll(A, 7 if ext else 3, 0), 8 if ext else 3, 1), (0, 0), 5 if ext else 3) * (0.30 if ext else 0.35)

    def over(rgb, a):
        a = a[..., None]
        oa = out[..., 3:4]
        na = a + oa * (1 - a)
        out[..., :3] = (rgb * a + out[..., :3] * oa * (1 - a)) / np.maximum(na, 1e-6)
        out[..., 3:4] = na

    dark = np.broadcast_to(np.array([120, 82, 30], np.float32), (h, w, 3))
    for i in range(ext, 0, -1):
        over(dark, np.roll(np.roll(A, i, 0), i, 1))
    over(face, A)
    return out


def _ink(A, color, ext=None):
    """Dark-ink text for light backgrounds: solid colour, slightly lighter at the top, soft shadow.
    ext: how deep the raised sides are (script names use 1, so the fine strokes stay clean)."""
    h, w = A.shape
    ys = np.nonzero(A.max(1) > 0.1)[0]
    y0, y1 = (ys.min(), ys.max()) if len(ys) else (0, h)
    t = np.clip((np.arange(h) - y0) / max(1, y1 - y0), 0, 1)[:, None, None]
    c = np.array(color, np.float32)
    face = np.broadcast_to(c * (1.18 - 0.22 * t), (h, w, 3)).clip(0, 255).astype(np.float32)
    # a light bevel on the upper-left edges, so the letters look raised
    Ab = cv2.GaussianBlur(A, (0, 0), 1.2)
    lit = np.clip(-(cv2.Sobel(Ab, cv2.CV_32F, 1, 0, ksize=3) * 0.6 + cv2.Sobel(Ab, cv2.CV_32F, 0, 1, ksize=3) * 0.8) * 1.4, 0, 1)
    face = np.clip(face + lit[..., None] * 85, 0, 255)
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = (60, 40, 30)
    out[..., 3] = cv2.GaussianBlur(np.roll(np.roll(A, 2, 0), 2, 1), (0, 0), 2.5) * 0.10  # a barely-there shadow: no dark smudge beside the letters

    def over(rgb, a):
        a = a[..., None]
        oa = out[..., 3:4]
        na = a + oa * (1 - a)
        out[..., :3] = (rgb * a + out[..., :3] * oa * (1 - a)) / np.maximum(na, 1e-6)
        out[..., 3:4] = na

    deep = np.broadcast_to(c * 0.45, (h, w, 3)).astype(np.float32)  # the sides of the raised letters
    # (the raised dark sides of the letters are gone: they read as a shadow smeared to the lower right)
    over(face, A)
    return out


_HALO_SOFT = 0.0  # set per design from its "text_halo": 0 = none (the default), under 1 = a soft cloud with no edges, 1 = the old boxed haze


def _flat(A, color, halo=None):
    """Crisp printed lettering (capitals, parents' names, addresses): one solid colour and a faint soft shadow,
    no raised edges, so even small lines stay sharp and clear. halo: (r, g, b) of a soft glow around the
    letters, only where the background is too busy or too close in tone (set by the quality pass)."""
    h, w = A.shape
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = (40, 28, 20) if sum(color) < 380 else (10, 8, 20)
    out[..., 3] = cv2.GaussianBlur(np.roll(np.roll(A, 3, 0), 2, 1), (0, 0), 2.5) * (0.08 if sum(color) < 380 else 0.22)
    if halo is not None:  # a soft, feathered panel behind the line (not a glow traced around each letter)
        ys, xs = np.nonzero(A > 0.05)
        panel = np.zeros_like(A)
        if len(ys):
            if _HALO_SOFT < 1:  # a design that asks for a lighter haze: no hard edge, a cloud that fades inside the line
                y0, y1, x0, x1 = max(0, ys.min() - 2), min(h, ys.max() + 4), max(0, xs.min() - 4), min(w, xs.max() + 4)
            else:
                y0, y1, x0, x1 = max(0, ys.min() - 10), min(h, ys.max() + 12), max(0, xs.min() - 18), min(w, xs.max() + 18)
            panel[y0:y1, x0:x1] = 1
        out[..., :3] = halo
        out[..., 3] = cv2.GaussianBlur(panel, (0, 0), 12 if _HALO_SOFT >= 1 else 18) * 0.55 * min(1.0, _HALO_SOFT)
    a = A[..., None]
    oa = out[..., 3:4]
    na = a + oa * (1 - a)
    out[..., :3] = (np.array(color, np.float32) * a + out[..., :3] * oa * (1 - a)) / np.maximum(na, 1e-6)
    out[..., 3:4] = na
    return out


def _style(A, style, ext=3, fine=False, flat=False, halo=None):
    """style: None/"gold" for the gold bevel, or an (r, g, b) ink colour. fine: thin script, shallow edges.
    flat: crisp printed capitals and serif lines in an ink colour."""
    if style is None or style == "gold":
        return _stylize(A, 0 if flat else (1 if fine else ext))
    if flat:
        return _flat(A, style, halo)
    return _ink(A, style, 1 if fine else None)


def _soft_copy(src, dst, sigma):
    """Blurred copy of a transparent PNG (blurred with premultiplied alpha, so edges don't go dark)."""
    a = np.asarray(Image.open(src).convert("RGBA"), np.float32) / 255
    pm = a[..., :3] * a[..., 3:4]
    pm = cv2.GaussianBlur(pm, (0, 0), sigma)
    al = cv2.GaussianBlur(a[..., 3], (0, 0), sigma)[..., None]
    rgb = pm / np.maximum(al, 1e-4)
    Image.fromarray((np.concatenate([rgb, al], 2).clip(0, 1) * 255).astype(np.uint8), "RGBA").save(dst)


def art_png(mask_path, height, max_w, style, path):
    """Pre-drawn artwork (e.g. Arabic calligraphy) stored as a white-on-transparent mask, coloured like text."""
    m = Image.open(mask_path).convert("RGBA").split()[-1]
    scale = height / m.height
    if max_w and m.width * scale > max_w:
        scale = max_w / m.width
    m = m.resize((max(1, int(m.width * scale)), max(1, int(m.height * scale))), Image.LANCZOS)
    pad = 40
    im = Image.new("L", (m.width + 2 * pad, m.height + 2 * pad), 0)
    im.paste(m, (pad, pad))
    return _save_rgba(_style(np.asarray(im, np.float32) / 255, style), path)


def _balanced_lines(text, most, per_line):
    words = text.split()
    n = max(1, min(most, len(words), -(-len(text) // per_line)))
    lines, left = [], words
    for k in range(n, 1, -1):  # cut so each line is about the same length
        goal = len(" ".join(left)) / k
        cut = min(range(1, len(left)), key=lambda i: abs(len(" ".join(left[:i])) - goal))
        lines.append(" ".join(left[:cut]))
        left = left[cut:]
    return "\n".join(lines + [" ".join(left)])


SCRIPT_FONTS = ("KaushanScript", "GreatVibes", "Parisienne", "AlexBrush", "PinyonScript", "Allura", "RougeScript")


def _is_script(font_path):
    return any(k in Path(str(font_path)).name for k in SCRIPT_FONTS)


URDU_ONLY = re.compile("[\u0679\u0688\u0691\u06BA\u06BE\u06C1\u06C3\u06CC\u06D2\u06D3]")  # ٹ ڈ ڑ ں ھ ہ ۃ ی ے ۓ
GOLD_FLAT = (214, 172, 92)  # flat gold used when a gold line needs a glow behind it
_cmaps = {}


def _missing_glyphs(font_path, text):
    """Letters in text that the font has no shape for (they would show as empty boxes)."""
    key = str(font_path)
    if key not in _cmaps:
        try:
            from fontTools.ttLib import TTFont
            _cmaps[key] = set(TTFont(key, lazy=True).getBestCmap() or {})
        except Exception:
            _cmaps[key] = None
    cm = _cmaps[key]
    if not cm:
        return []
    return [c for c in set(text) if not c.isspace() and ord(c) not in cm and ord(c) > 31]


ARABIC = re.compile("[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def text_png(text, font_path, size, max_w, path, style=None, bold=False, wrap=False, halo=None):
    """Drawn in the design's font at a light-to-medium weight: no outline, no raised edges, capitals spaced."""
    if ARABIC.search(text):  # Urdu in Noto Nastaliq Urdu, Arabic in Amiri; joined and right to left
        font_path = FONTS / ("NotoNastaliqUrdu-VF.ttf" if URDU_ONLY.search(text) or not (FONTS / "Amiri-Regular.ttf").exists()
                             else "Amiri-Regular.ttf")
    elif _missing_glyphs(font_path, text):  # a letter this font doesn't have: a font that has it, never a box
        font_path = next((FONTS / n for n in ("EBGaramond-VF.ttf", "CormorantGaramond-VF.ttf", "Lora-VF.ttf")
                          if not _missing_glyphs(FONTS / n, text)), font_path)
    fine = _is_script(font_path)
    want = size
    sp = _font(font_path, size).getlength(" ")
    if " " in text and sp < size * 0.2:  # script fonts with a tiny space: "MohammedAyaan" -> "Mohammed Ayaan"
        text = text.replace(" ", " " * min(4, int(-(-size * 0.26 // max(sp, 1)))))
    trk = _tracking(font_path, text)

    def fit_size(t, sz):
        while True:
            fnt = _font(font_path, sz)
            box = _tbox(t, fnt, sz, trk)
            if not max_w or box[2] - box[0] <= max_w or sz <= 12:
                return sz, fnt, box
            sz -= 2

    size, f, bb = fit_size(text, size)
    words = text.split()
    if wrap and size < want * 0.8 and len(words) > 1:
        # a long hall name or family list goes on two lines (three if two are still too wide) rather than
        # being shrunk small
        def split(n):
            best = None
            for cuts in itertools.combinations(range(1, len(words)), n - 1):
                parts = [" ".join(words[a:b]) for a, b in zip((0,) + cuts, cuts + (len(words),))]
                score = max(len(x) for x in parts)
                if best is None or score < best[0]:
                    best = (score, "\n".join(parts))
            return best[1]

        t2 = split(2)
        s2, f2, b2 = fit_size(t2, want)
        text, size, f, bb = t2, s2, f2, b2
        for n in ((3,) if fine or len(words) < 5 else (3, 4)):  # a narrow arch: three or four short lines read better than one tiny
            if size < want * 0.8 and len(words) >= n and not (fine and n > 2 and len(words) <= 3):
                tn = split(n)
                sn, fn, bn = fit_size(tn, want)
                if sn > size:
                    text, size, f, bb = tn, sn, fn, bn
    bb = [int(round(v)) for v in bb]
    pad = 40
    im = Image.new("L", (max(1, bb[2] - bb[0]) + 2 * pad, max(1, bb[3] - bb[1]) + 2 * pad), 0)
    if trk:
        _draw_tracked(im, (pad - bb[0], pad - bb[1]), text, f, size, trk)
    else:
        ImageDraw.Draw(im).multiline_text((pad - bb[0], pad - bb[1]), text, font=f, fill=255, align="center",
                                          spacing=size // 4)
    if halo is not None and (style is None or style == "gold"):
        style = GOLD_FLAT
    return _save_rgba(_style(np.asarray(im, np.float32) / 255, style, fine=fine, flat=True, halo=halo), path)


def scroll_divider_png(width, path, style=None):
    """Our own ornamental divider: a central diamond with two curling scrolls and fine tapering lines."""
    S = 3  # drawn large, then scaled down for smooth curves
    w, h = (width + 40) * S, 56 * S
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    cy, m = h // 2, w // 2
    d.polygon([(m - 16 * S, cy), (m, cy - 12 * S), (m + 16 * S, cy), (m, cy + 12 * S)], fill=255)
    for sgn in (-1, 1):
        # a scroll: a curl that opens away from the middle, then a line that tapers to a fine point
        pts = []
        for i in range(0, 361, 6):
            a = math.radians(i)
            r = (11 - 6 * i / 360) * S
            pts.append((m + sgn * (34 * S + r * math.cos(a)), cy - 2 * S + r * math.sin(a) * sgn))
        d.line(pts, fill=255, width=int(2.6 * S))
        x0 = m + sgn * 46 * S
        x1 = m + sgn * (width // 2) * S
        n = 40
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            d.line([(x0 + (x1 - x0) * t0, cy), (x0 + (x1 - x0) * t1, cy)], fill=255, width=max(1, int((3.2 - 2.4 * t0) * S)))
        d.ellipse([x1 - 3 * S, cy - 3 * S, x1 + 3 * S, cy + 3 * S], fill=255)
    im = im.resize((w // S, h // S), Image.LANCZOS)
    return _save_rgba(_style(np.asarray(im, np.float32) / 255, style, 2), path)


def divider_png(width, path, style=None, kind=None):
    if kind == "scroll":
        return scroll_divider_png(width, path, style)
    h = 40
    im = Image.new("L", (width + 40, h), 0)
    d = ImageDraw.Draw(im)
    cy, x0, x1 = h // 2, 20, width + 20
    d.line([(x0 + 14, cy), (x1 - 14, cy)], fill=255, width=4)
    for x, s in ((x0, 1), (x1, -1)):
        d.polygon([(x, cy), (x + 16 * s, cy - 7), (x + 30 * s, cy), (x + 16 * s, cy + 7)], fill=255)
    m = (x0 + x1) // 2
    d.polygon([(m - 12, cy), (m, cy - 9), (m + 12, cy), (m, cy + 9)], fill=255)
    return _save_rgba(_style(np.asarray(im, np.float32) / 255, style, 2), path)


def _save_rgba(rgba, path):
    img = np.clip(rgba, 0, 255)
    img[..., 3] = np.clip(rgba[..., 3] * 255, 0, 255)
    Image.fromarray(img.astype(np.uint8), "RGBA").save(path)
    return img.shape[1], img.shape[0]


# --------------------------------------------------------------------------- reading a card
def load_categories():
    path = ROOT / "categories.json"
    if not path.exists():
        return {}
    return {c["id"]: c for c in json.loads(path.read_text(encoding="utf-8"))["categories"]}


def card_prompt(cat):
    """Builds the card-reading instructions from the occasion's own form fields."""
    lines = []
    for sec in cat.get("sections", []):
        for f in sec["fields"]:
            how = "in CAPITALS" if f.get("caps") else "in normal case"
            lines.append(f'- {f["key"]}: {f["label"]} ({how}), e.g. {f.get("hint", "")}')
    ev = "; ".join(f'{f["key"]}: {f["label"]}{" in CAPITALS" if f.get("caps") else ""}'
                   for f in cat.get("events", {}).get("fields", []))
    return (f"You are reading a photo of {cat.get('card_hint', 'an invitation card')} (English, may include Urdu/Hindi).\n"
            "Fill in the save_card tool with what is printed on the card.\n"
            "fields:\n" + "\n".join(lines) + "\n"
            f"events (one entry per event, in date order): {ev}\n"
            "Keep each line short (under ~35 characters). Use an empty string for anything not on the card. "
            "invite_hosts is only the inviting side's PARENTS (e.g. 'MRS & MR. <father's name>'). Never put there, "
            "or in any other field, the names printed under 'Under the guardianship of', 'With the blessings of', "
            "'Under the patronage of', 'In the presence of' or similar (grandparents, elders, other relatives); "
            "leave those names out entirely. "
            "If a person's name isn't printed (often the bride's), leave that name and its short form empty: "
            "never put words such as 'Daughter of' or 'D/O' in a name field.\n"
            "If the card announces TWO couples (for example two sisters' engagements or weddings together), put the "
            "FIRST couple in fields (bride_name, bride_short, groom_name, groom_short and their parents) and the "
            "SECOND couple's own names and parents in second_couple, so each bride stays paired with HER groom, "
            "in the order the card lists them. Never join two people's names with '&' inside one name field. When "
            "both brides (or both grooms) have the same parents, put those parents in both couples. The shared "
            "wording ('our beloved daughters') stays in the invitation lines. "
            "When the card lists several parents' names in a row after the people (for example '(D/o A) B) C'), "
            "give them to the brides in the order printed: the first father to the first bride, the second to the "
            "second; a name beyond the number of people is a relative and is left out. Put 'Late' in front of a "
            "deceased father's name.\n"
            "If one function is held in two DIFFERENT places (for example the Nikah at a masjid and the dinner or "
            "lunch at a function hall), add two events: one for each place, each with its own place, address and "
            "time, the first with the function's name (e.g. 'Nikah') and the second named as the card says (e.g. "
            "'Nikah Dinner'), or the same name if it does not say. If the dinner or lunch is at the SAME place "
            "(e.g. 'Nikah after Isha, dinner follows'), keep ONE event and put both in its time "
            "(e.g. 'AFTER ISHA, DINNER FOLLOWS').")


# a card for TWO couples (for example two sisters' engagements on one card): the second couple's own names and
# parents are kept as c2_<key> next to the first couple's usual keys
COUPLE_KEYS = ("bride_name", "bride_short", "bride_father", "bride_relation", "groom_name", "groom_short",
               "groom_father", "groom_relation", "groom_nickname")


def card_tool(cat):
    """A form the model must fill in, so the answer always comes back as valid data."""
    def props(defs):
        return {f["key"]: {"type": "string", "description": f["label"]} for f in defs}
    field_defs = [f for sec in cat.get("sections", []) for f in sec["fields"]]
    event_defs = cat.get("events", {}).get("fields", [])
    return {
        "name": "save_card",
        "description": "Save the details read from the invitation card.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fields": {"type": "object", "properties": props(field_defs)},
                "events": {"type": "array", "items": {"type": "object", "properties": props(event_defs)}},
                "second_couple": {"type": "object", "properties": {k: {"type": "string"} for k in COUPLE_KEYS},
                                  "description": "Only when the card announces TWO couples: the second couple's own "
                                                 "names and parents. Leave out for an ordinary one-couple card."},
                "host_side": {"type": "string", "enum": ["groom", "bride", ""],
                              "description": "Whose family sends this card: 'bride' when the bride is named first "
                                             "or her parents invite (e.g. 'marriage of our daughter'), else 'groom'."},
            },
            "required": ["fields", "events"],
        },
    }


def _clean_card(got):
    """Keeps only text values, whatever shape came back."""
    if not isinstance(got, dict):
        return {"fields": {}, "events": []}
    fields = {k: str(v) for k, v in (got.get("fields") or {}).items() if isinstance(v, (str, int, float))}
    if got.get("host_side") in ("bride", "groom"):
        fields["host_side"] = got["host_side"]
    sc = got.get("second_couple")
    if isinstance(sc, dict):
        for k in COUPLE_KEYS:
            if isinstance(sc.get(k), (str, int, float)) and str(sc[k]).strip():
                fields["c2_" + k] = str(sc[k])
    events = [{k: str(v) for k, v in e.items() if isinstance(v, (str, int, float))}
              for e in (got.get("events") or []) if isinstance(e, dict)]
    return {"fields": fields, "events": events}


AI_MODELS = {
    "accurate": lambda: os.environ.get("INVITE_AI_MODEL", "claude-sonnet-5-5"),
    "approximate": lambda: os.environ.get("INVITE_AI_MODEL_FAST", "claude-haiku-5-5"),
}


def read_card(image_url, category="marriage", quality="accurate"):
    """image_url: one photo's address, or a list of them (e.g. a separate Nikah card and Valima card)."""
    urls = [u for u in (image_url if isinstance(image_url, (list, tuple)) else [image_url]) if u][:4]
    import anthropic
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        raise ValueError("Reading card photos needs a Claude API key. Add ANTHROPIC_API_KEY=... to the "
                         "worker's .env (from console.anthropic.com), restart the worker, or type the details instead.")
    cats = load_categories()
    cat = cats.get(category) or cats.get("marriage") or {}
    model = AI_MODELS.get(quality, AI_MODELS["accurate"])()
    client = anthropic.Anthropic()  # uses ANTHROPIC_API_KEY
    log(f"reading card ({quality}) with", model)
    tool = card_tool(cat)
    prompt = card_prompt(cat) + "\nAnswer only by calling the save_card tool."
    if len(urls) > 1:
        prompt = (f"There are {len(urls)} photos: separate printed cards for the same family's celebration (for example "
                  "one for the Nikah and one for the Valima). Read all of them and combine them into ONE answer: the "
                  "people's names and families once, and every function from every card as its own event, in date "
                  "order, without repeating a function that appears on more than one card.\n") + prompt
    # Forcing the tool is the most reliable, but some models (e.g. Sonnet 5.5) refuse a forced
    # tool_choice; for those we ask nicely and also accept a JSON answer written as text.
    forced = model not in _NO_FORCED_TOOL
    last_error = None
    for attempt in (1, 2, 3):
        try:
            msg = client.messages.create(
                model=model,
                max_tokens=4000,
                tools=[tool],
                tool_choice={"type": "tool", "name": "save_card"} if forced else {"type": "auto"},
                messages=[{"role": "user", "content": [
                    *({"type": "image", "source": {"type": "url", "url": u}} for u in urls),
                    {"type": "text", "text": prompt},
                ]}],
            )
            got = None
            for blk in msg.content:
                if getattr(blk, "type", "") == "tool_use" and blk.name == "save_card":
                    got = _clean_card(blk.input)
            if got is None:  # answered in text: take the JSON out of it
                text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
                got = _clean_card(_json_from_text(text))
            if any(v.strip() for v in got["fields"].values()) or got["events"]:
                return got
            last_error = "nothing could be read from the photo"
        except anthropic.AuthenticationError:
            raise ValueError("The Claude API key in the worker's .env was not accepted. Check ANTHROPIC_API_KEY.")
        except anthropic.BadRequestError as e:
            if forced and "tool_choice" in str(e):
                _NO_FORCED_TOOL.add(model)
                forced = False
                log(f"{model} does not accept a forced tool; asking without forcing")
                continue
            if "credit" in str(e).lower():
                raise ValueError("The Claude API account is out of credit. Add credit at platform.claude.com.")
            last_error = str(e)[:200]
        except anthropic.APIStatusError as e:
            if "credit" in str(e).lower():
                raise ValueError("The Claude API account is out of credit. Add credit at platform.claude.com.")
            last_error = str(e)[:200]
        except anthropic.APIError as e:
            last_error = str(e)[:200]
        log(f"card reading attempt {attempt} failed: {last_error}")
    other = "Approximate" if quality == "accurate" else "Most accurate"
    raise ValueError(f"The AI couldn't read this card. Try a clearer, straight photo in good light, try "
                     f"'{other}', or type the details instead.")


_NO_FORCED_TOOL = set()


def _json_from_text(text):
    """Best-effort: the first {...} block in the text, tolerating trailing commas."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    raw = m.group(0)
    for candidate in (raw, re.sub(r",\s*([}\]])", r"\1", raw)):
        try:
            return json.loads(candidate)
        except ValueError:
            pass
    return {}


# --------------------------------------------------------------------------- rendering
def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + p.stderr[-3000:])


CARD_SECONDS = float(os.environ.get("INVITE_CARD_SECONDS", "7.5"))  # how long every card's words stay up
def probe_duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(p.stdout.strip() or 0)


_PARENT_OF = re.compile(r"^\s*(?:(?:son|daughter)\s+of|[sd]\s*/\s*o)\b", re.I)


def _add_parents_lines(scene, fmt):
    """Some families print "Ayaan with Daughter of" instead of the bride's name. Then the parents must be
    named too, so a line with them goes under that name, and the lines around make room for it."""
    slots = scene.get("slots") or []
    adds = []
    for who in ("groom", "bride"):
        anchor = next((x for x in slots if x.get("text") == "{%s_short}" % who), None)
        father = fmt[f"{who}_father"].strip()
        if not anchor or not father or not _PARENT_OF.match(fmt[f"{who}_short"]):
            continue
        if father.lower() in fmt[f"{who}_short"].lower():
            continue  # the parents are already written in
        small = next((x for x in slots if x.get("text") == "{couple_line}"), None)
        size = max(30, int((small or {}).get("size", 30) * 1.2))
        line = {"text": "{%s_parents_label} {%s_father}" % (who, who), "font": "caps", "size": size,
                "max_width": anchor.get("max_width") or 900, "x": anchor.get("x", 540),
                "in": anchor.get("in", 0) + 8, "dur": anchor.get("dur", 24)}
        if small and small.get("color"):
            line["color"] = small["color"]
        adds.append((anchor["y"], anchor.get("size", 100), line, int(size * 1.9)))
    if not adds:
        return scene
    total = sum(a[3] for a in adds)
    moved = []
    for x in slots:
        if x.get("type", "text") in ("text", "divider", "art") and "y" in x:
            below = sum(g for ay, _, _, g in adds if ay < x["y"])
            x = {**x, "y": int(x["y"] - total / 2 + below)}
        moved.append(x)
    for ay, asz, line, g in adds:
        above = sum(g2 for ay2, _, _, g2 in adds if ay2 < ay)
        moved.append({**line, "y": int(ay + 0.5 * asz + g / 2 - total / 2 + above)})
    return {**scene, "slots": moved}


# Lettering: each design gets one of these sets (by its style number), so invitations don't all look alike.
# (script for names, caps for labels, serif for dates and details); all SIL Open Font License, in fonts/.
# The typography systems. names: the couple's names; title: headings such as "Nikah Ceremony" or "Save the
# Dates"; caps: labels and lines in capitals; serif: invitation lines, dates, venues and addresses.
ROYAL_LUXURY = {"script": "PinyonScript-Regular.ttf", "title": "CormorantGaramond-VF.ttf",
                "caps": "CormorantGaramond-VF.ttf", "serif": "EBGaramond-VF.ttf"}
# Modern: Playfair Display + Lora + Montserrat Light (the plan's modern combination)
MODERN_ELEGANCE = {"script": "Playfair-VF.ttf", "title": "Playfair-VF.ttf",
                   "caps": "MontserratLight-VF.ttf", "serif": "Lora-VF.ttf"}
# Traditional: Cinzel headings and labels + Great Vibes for the couple's names + EB Garamond details
ROYAL_TRADITIONAL = {"script": "GreatVibes-Regular.ttf", "title": "Cinzel-VF.ttf", "caps": "Cinzel-VF.ttf",
                     "serif": "EBGaramond-VF.ttf"}
# Cormorant Garamond titles with EB Garamond details is the default: most designs get it
# Hyderabad / Nizami direction: Cormorant Garamond titles with EB Garamond details for most designs, Cinzel for
# some; modern elegance only when the customer picks it (index 6, outside the six the designs take turns with)
# more combinations from the plan's own lists (section 3), each for a style of section 8:
# Classic: Libre Baskerville headings and capitals, Alex Brush names, Lato details (ivory, minimalist floral)
CLASSIC_BASKERVILLE = {"script": "AlexBrush-Regular.ttf", "title": "LibreBaskerville-VF.ttf",
                       "caps": "LibreBaskerville-VF.ttf", "serif": "Lato-Regular.ttf"}
# Champagne: Cormorant Garamond headings, Allura names, Montserrat Light details and capitals (ivory and champagne)
CHAMPAGNE = {"script": "Allura-Regular.ttf", "title": "CormorantGaramond-VF.ttf",
             "caps": "MontserratLight-VF.ttf", "serif": "MontserratLight-VF.ttf"}
# Mughal: Cinzel headings and capitals, Pinyon Script names, Lora details (Mughal royal, emerald and gold)
MUGHAL = {"script": "PinyonScript-Regular.ttf", "title": "Cinzel-VF.ttf", "caps": "Cinzel-VF.ttf",
          "serif": "Lora-VF.ttf"}
# Contemporary: Playfair Display headings, Great Vibes names, Lato Light details, Montserrat Light capitals
CONTEMPORARY = {"script": "GreatVibes-Regular.ttf", "title": "Playfair-VF.ttf", "caps": "MontserratLight-VF.ttf",
                "serif": "Lato-Light.ttf"}
FONT_SETS = [ROYAL_LUXURY, ROYAL_LUXURY, ROYAL_TRADITIONAL, ROYAL_LUXURY, ROYAL_LUXURY, ROYAL_TRADITIONAL,
             MODERN_ELEGANCE, CLASSIC_BASKERVILLE, CHAMPAGNE, MUGHAL, CONTEMPORARY]
DESIGN_SETS = 6
# the customer's choices in the app, in this order: royal luxury, modern, traditional, classic, champagne, mughal,
# contemporary (the app's lettering pictures font_0..font_6 follow the same order)
CUSTOMER_FONT_SETS = [0, 6, 2, 7, 8, 9, 10]
# the same point size looks bigger or smaller in different fonts; this evens them out
FONT_SCALE = {"Parisienne-Regular.ttf": 0.9, "PinyonScript-Regular.ttf": 1.05, "Allura-Regular.ttf": 1.12,
              "CormorantGaramond-VF.ttf": 1.12, "EBGaramond-VF.ttf": 1.05, "Lora-VF.ttf": 0.95,
              "Montserrat-VF.ttf": 0.88, "MontserratLight-VF.ttf": 0.9, "MarcellusSC-Regular.ttf": 1.04,
              "LibreBaskerville-VF.ttf": 0.86, "Lato-Regular.ttf": 0.95, "Lato-Light.ttf": 0.95,
              "AlexBrush-Regular.ttf": 1.08}
# slots in the "script" font that carry people's names keep the names font; others (headings) use the title font
NAME_KEYS = ("{groom_short}", "{bride_short}", "{groom_name}", "{bride_name}", "{compliments}", "{name}",
             "{baby_name}", "{child_name}", "{groom_nickname}", "{monogram}")


def slot_font(fonts, s):
    """The font file for a text slot (see NAME_KEYS) and the scale a script-sized slot needs in a roman font."""
    role = s.get("font", "serif")
    if role == "script" and not any(k in s.get("text", "") for k in NAME_KEYS):
        role = "title"
    fp = fonts.get(role) or fonts["script"]
    k = 1.0
    if s.get("font") == "script" and not _is_script(fp):
        k = 0.72 if "Cinzel" in fp.name else 0.82 if "Cormorant" in fp.name else 0.8  # set for script letters
    return fp, k


_codes_cache = {}


LETTERING = {"royal": 0, "traditional": 2, "modern": 6, "classic": 7, "champagne": 8, "mughal": 9, "contemporary": 10}


def lettering_style(name, tpl):
    """Which of the plan's lettering styles suits a design (section 8: each style its own identity):
    traditional for Nikah, masjid and night-sky designs; modern for the photo-style and sketch designs;
    royal luxury (the default) for palaces, arches, marble, ivory and gold. A design may name its own
    ("lettering": "royal" | "traditional" | "modern"); a colour mix follows its base design."""
    own = tpl.get("lettering")
    if own in LETTERING:
        return own
    base = name if (TEMPLATES / name / "template.json").exists() else _mixes().get(name, {}).get("base", name)
    n = base.lower()
    if any(w in n for w in ("nikah", "noor", "masjid", "moonlit", "night_walima", "mosque")):
        return "traditional"
    if n.startswith(("fc_", "sk_")) or any(w in n for w in (
            "reception", "baraat_lights", "sangeet", "journey",  # photo-style and modern stories
            "baraat_dance", "fireworks", "dholki", "dholak", "marigold", "haldi_glow",  # contemporary, festive
            "babyshower", "birthday", "cradle")):  # the other occasions
        return "modern"
    return "royal"



# the lettering designs had before the style-based choice: kept for designs still waiting for their review
_OLD_TRADITIONAL = {**ROYAL_TRADITIONAL, "script": "Cinzel-VF.ttf"}
_OLD_MODERN = {**MODERN_ELEGANCE, "serif": "Montserrat-VF.ttf"}
_OLD_SETS = [ROYAL_LUXURY, ROYAL_LUXURY, _OLD_TRADITIONAL, ROYAL_LUXURY, ROYAL_LUXURY, _OLD_TRADITIONAL, _OLD_MODERN]


def _old_font_set(name, tpl):
    k = tpl.get("font_set")
    if isinstance(tpl.get("_customer_font"), int):
        k = tpl["_customer_font"]
    if isinstance(k, dict):  # a design with its own lettering
        fs = dict(tpl["fonts"])
        fs.update(k)
        return {key: FONTS / v for key, v in fs.items()}
    if k is None:
        if not _codes_cache:
            try:
                _codes_cache.update(json.loads((ROOT / "style_codes.json").read_text(encoding="utf-8")))
            except Exception:
                pass
        code = _codes_cache.get(name, "")
        k = (int(code[3:]) - 1) % DESIGN_SETS if code[3:].isdigit() else 0
    fs = dict(tpl["fonts"])
    fs.update(_OLD_SETS[k] if 0 <= k < len(_OLD_SETS) else _OLD_SETS[k % DESIGN_SETS])
    return {key: FONTS / v for key, v in fs.items()}


def font_set(name, tpl):
    """The design's lettering, chosen by its style (lettering_style); a customer's own choice in the app is
    applied on top of this (apply_text_style). A design still waiting for its review (on_hold) keeps the
    lettering it had."""
    if on_hold(name):
        return _old_font_set(name, tpl)
    if tpl.get("lettering") == "own" and not isinstance(tpl.get("_customer_font"), int):
        # a design that keeps its own fonts (e.g. one made to match a studio's video), unless the customer picks
        return {key: FONTS / v for key, v in tpl["fonts"].items()}
    k = LETTERING[lettering_style(name, tpl)]
    if isinstance(tpl.get("_customer_font"), int):
        k = tpl["_customer_font"]
    fs = dict(tpl["fonts"])
    fs.update(FONT_SETS[k] if 0 <= k < len(FONT_SETS) else FONT_SETS[k % DESIGN_SETS])
    return {key: FONTS / v for key, v in fs.items()}


# The customer's own choices for the lettering (order field "text_style"):
#   {"font": 0-5 (one of FONT_SETS), "size": "smaller" | "normal" | "larger", "position": "higher" | "auto" | "lower"}
TEXT_SIZES = {"smaller": 0.9, "normal": 1.0, "larger": 1.15}
TEXT_NUDGE = {"higher": -110, "auto": 0, "lower": 110}  # pixels; the open-space search still keeps text clear


def apply_text_style(tpl, style):
    """A copy of the design with the customer's font, text size and position applied."""
    if not isinstance(style, dict) or not style:
        return tpl
    import copy
    t = copy.deepcopy(tpl)
    f = style.get("font")
    if isinstance(f, int) and not isinstance(f, bool) and 0 <= f < len(CUSTOMER_FONT_SETS):
        t["_customer_font"] = CUSTOMER_FONT_SETS[f]
    k = TEXT_SIZES.get(style.get("size"), 1.0)
    if k != 1.0:
        for sc in t.get("scenes", []):
            words = [x for x in sc.get("slots", []) if x.get("type") in (None, "text", "art", "divider")]
            if not words:
                continue
            mid = (min(x["y"] for x in words) + max(x["y"] for x in words)) / 2
            for x in words:  # bigger letters, and the lines spread apart to match
                if x.get("type") == "divider":
                    x["width"] = int(x.get("width", 260) * k)
                else:
                    x["size"] = int(x["size"] * k)
                x["y"] = int(mid + (x["y"] - mid) * k)
    nudge = TEXT_NUDGE.get(style.get("position"), 0)
    if nudge:
        t["_text_nudge"] = nudge
    return t


# The couple's names, the hall and the families inviting are what guests look for: drawn bigger and bold.
EMPHASIS = ("{venue}", "{groom_short}", "{bride_short}", "{groom_name}", "{bride_name}", "{invite_hosts}",
            "{compliments}")
EMPHASIS_SCALE = {False: 1.1, True: 1.3}  # script names grow a little, small capitals (the hall) more


def _move_y(s, d):
    """Moves a line; its design height (_y0, used when a crowded card steps back to its own sizes) moves too."""
    s["y"] = int(s["y"] + d)
    if "_y0" in s:
        s["_y0"] = int(s["_y0"] + d)


def _close_empty(scene, fmt):
    """A line with nothing to say (no bride's name on the card, no nickname) leaves no hole: the lines below it
    move up by the space it took, so the card reads as one block."""
    slots = scene.get("slots") or []

    def movable(s):
        return s.get("type") in (None, "text", "divider", "art") and "y" in s

    def gone(s):
        if s.get("type") == "art":
            return bool(s.get("if")) and not str(fmt[s["if"]]).strip()
        if s.get("type") not in (None, "text") or "text" not in s:
            return False
        if "{" not in s["text"] or "{couple_title}" in s["text"]:  # a design's own spacer, or never drawn
            return False
        return not s["text"].format_map(fmt).strip()

    empties = sorted({s["y"] for s in slots if movable(s) and gone(s)}, reverse=True)
    if not empties:
        return scene
    new = [dict(s) for s in slots]
    for ye in empties:  # from the bottom up, so each shift is measured on lines that have not moved yet
        kept = [s["y"] for s in new if movable(s) and not gone(s)]
        if ye in kept:  # another line shares that height (side by side): nothing to close
            continue
        above, below = [y for y in kept if y < ye], [y for y in kept if y > ye]
        if not below:
            continue
        shift = (min(below) - ye) if not above else min(ye - max(above), min(below) - ye)
        for s in new:
            if movable(s) and s["y"] > ye:
                _move_y(s, -shift)
    return {**scene, "slots": new}


def _divider_under_label(scene, fmt):
    """On the groom's and bride's cards the ornament sits right under "THE GROOM" / "THE BRIDE", above the name,
    instead of under the name; the lines keep their own spacing."""
    if scene.get("id") not in ("groom", "bride"):
        return scene
    slots = [dict(s) for s in scene.get("slots") or []]
    def ys():
        return sorted((s for s in slots if s.get("type") in (None, "text", "divider", "art") and "y" in s),
                      key=lambda s: s["y"])
    order = [s for s in ys() if s.get("type") != "text" and s.get("type") is not None
             or str(s.get("text", "")).format_map(fmt).strip()]  # the lines that are drawn
    div = next((s for s in order if s.get("type") == "divider"), None)
    lab = next((s for s in order if "_label}" in str(s.get("text", "")) and "parents" not in s["text"]), None)
    if not div or not lab or div["y"] < lab["y"]:
        return scene
    k_lab, k_div = order.index(lab), order.index(div)
    if k_div == k_lab + 1 or k_div == len(order) - 1:
        return scene
    # the ornament sits just under the label and the name just under the ornament, with little room between;
    # the lines under the name keep their spacing and give back most of the ornament's old room
    lsize = lab.get("size", 40)
    new_div = lab["y"] + int(lsize * 0.75) + 14
    name = order[k_lab + 1]
    new_name = new_div + 16 + int(name.get("size", 90) * 0.5) if name.get("type") in (None, "text") else new_div + 50
    shift_mid = new_name - name["y"]
    prev_old, next_old = order[k_div - 1]["y"], order[k_div + 1]["y"]
    g = next_old - div["y"]
    for s in order[k_lab + 1:k_div]:
        _move_y(s, shift_mid)
    shift_after = (prev_old + shift_mid) + g - next_old
    for s in order[k_div + 1:]:
        _move_y(s, shift_after)
    _move_y(div, new_div - div["y"])
    if div.get("in", 0) > lab.get("in", 0):  # it comes in with the label, before the name
        div["in"] = lab.get("in", 0) + 4
    return {**scene, "slots": slots}


def _snug_divider(pngs, scene_id):
    """After drawing (real heights known): on the groom's and bride's cards the ornament sits a small gap under
    "THE GROOM" / "THE BRIDE" and the name a small gap under the ornament; the lines below the name follow it
    and never touch it."""
    if scene_id not in ("groom", "bride"):
        return pngs
    rows = sorted([k for k, (p, w, h, s) in enumerate(pngs) if s.get("type") in (None, "text", "divider", "art")
                   and not s.get("wash")], key=lambda k: pngs[k][3]["y"])
    def text_of(k):
        return str(pngs[k][3].get("text", ""))
    lab = next((k for k in rows if "_label}" in text_of(k) and "parents" not in text_of(k)), None)
    div = next((k for k in rows if pngs[k][3].get("type") == "divider"), None)
    if lab is None or div is None or rows.index(div) != rows.index(lab) + 1 or rows.index(div) + 1 >= len(rows):
        return pngs
    out = [list(x) for x in pngs]

    def box(k):  # top and bottom of what is really drawn
        p, w, h, s = out[k]
        ink = _ink_box(p) if "_text" in s else None
        if ink:
            return s["y"] - h / 2 + ink[1], s["y"] - h / 2 + ink[3]
        return s["y"] - h / 2, s["y"] + h / 2

    def move(k, d):
        out[k][3] = {**out[k][3], "y": out[k][3]["y"] + d}

    gap = 18
    move(div, box(lab)[1] + gap - box(div)[0])
    after = rows[rows.index(div) + 1:]
    d = box(div)[1] + gap - box(after[0])[0]  # the name right under the ornament; the rest follows it
    for k in after:
        move(k, d)
    for a, b in zip(after, after[1:]):  # a long name on two lines pushes the lines below it down
        room = box(b)[0] - box(a)[1]
        if room < 34:
            for k in after[after.index(b):]:
                move(k, 34 - room)
    return [tuple(x) for x in out]


def _venue_heading(scene):
    """The hall's name reads as a heading on each function's card: at least a third bigger than the other
    detail lines (date, time, address) and close to the function's title."""
    slots = scene.get("slots") or []
    ven = [x for x in slots if "{venue}" in str(x.get("text", "")) and x.get("size")]
    if not ven:
        return scene
    details = [x["size"] for x in slots if x.get("type") in (None, "text") and x.get("size")
               and any(k in str(x.get("text", "")) for k in ("{date}", "{time}", "{address1}", "{address2}"))]
    titles = [x["size"] for x in slots if "{title}" in str(x.get("text", "")) and x.get("size")]
    want = max([int(1.3 * max(details))] if details else [0])
    if titles:
        want = max(want, int(0.7 * max(titles)))
    want = min(want, int(1.45 * max(x["size"] for x in ven)))  # grows, but within reason
    if titles:  # and stays below the function's name (a script title's letters are smaller for its size)
        tmax = max((x["size"], x.get("font")) for x in slots if "{title}" in str(x.get("text", "")) and x.get("size"))
        want = min(want, int((0.62 if tmax[1] == "script" else 0.75) * tmax[0]))
    new = []
    for x in slots:
        if x in ven and x["size"] < want:
            grow = want - x["size"]
            x = {**x, "size": want, "_venue_grow": grow, "_venue_s0": x["size"]}  # lines under it move down
        new.append(x)
    # the function's name still leads: never smaller than the hall's name (a script title has smaller letters)
    for k, x in enumerate(new):
        if "{title}" in str(x.get("text", "")) and x.get("size"):
            # (the lettering style may draw a "script" title in a serif at a smaller size: _min_px holds it up)
            new[k] = {**new[k], "_min_px": int(want * 1.05)}
    g = next((x.get("_venue_grow", 0) for x in new if "_venue_grow" in x), 0)
    if g:
        vy = next(x["y"] for x in new if "_venue_grow" in x)
        new = [{**x, "y": int(x["y"] + g * 0.6)} if x.get("y", 0) > vy and "_venue_grow" not in x
               else ({**x, "y": int(x["y"] + g * 0.3)} if "_venue_grow" in x else x) for x in new]
    return {**scene, "slots": new}


def _undo_venue(scene):
    """The hall's name back to the design's own size, for a card where the bigger heading does not fit."""
    if not any("_venue_s0" in x for x in scene.get("slots") or []):
        return scene
    return {**scene, "slots": [{k: v for k, v in {**x, "size": x["_venue_s0"]}.items()
                                if k not in ("_venue_s0", "_venue_grow")} if "_venue_s0" in x else x
                               for x in scene["slots"]]}


def _brisk_timing(scene):
    """The words come in soon after the card does and all within about a second, each line taking at most two
    thirds of a second to appear, so people have the whole card to read. A card that waits on purpose for its
    picture (doors opening before the first line, two seconds or more) keeps its wait."""
    slots = scene.get("slots") or []
    words = [s for s in slots if s.get("type") in (None, "text", "divider", "art")]
    if not words:
        return scene
    lo, hi = min(s.get("in", 0) for s in words), max(s.get("in", 0) for s in words)
    first = lo if lo > 60 else min(lo, 15)
    k = min(1.0, 30 / (hi - lo)) if hi > lo else 1.0
    new = []
    for s in slots:
        if s in words:
            s = {**s, "in": int(round(first + (s.get("in", 0) - lo) * k)), "dur": min(s.get("dur", 22), 20)}
        new.append(s)
    return {**scene, "slots": new}


def _reflow(pngs):
    """Names drawn bigger push the lines above and below apart, so nothing overlaps."""
    grows = [(s["y"], s["_grow"]) for _, _, _, s in pngs if s.get("_grow")]
    if not grows:
        return pngs
    out = []
    for p, w, h, s in pngs:
        if s.get("type") in ("image", "clip"):
            out.append((p, w, h, s))
            continue
        shift = sum(g / 2 if gy < s["y"] else -g / 2 if gy > s["y"] else 0 for gy, g in grows)
        out.append((p, w, h, {**s, "y": s["y"] + shift}))
    return out


def _edge_map(frame):
    """How much drawn detail (frames, flowers, people) each spot has, 0..1. frame: RGB at quarter size."""
    g = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY).astype(np.float32)
    ed = cv2.GaussianBlur(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3),
                                   cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)), (0, 0), 2.0)
    # pencil sketches have faint lines: judge detail against the picture's own strongest lines
    scale = float(np.clip(np.percentile(ed, 97) * 0.8, 12, 45))
    return np.clip(ed / scale, 0, 1)


def _busy_map(frame, dark_text):
    """0 = calm open space, 1 = decoration, frames, people or a colour the text would not show on.
    frame: RGB array 1080x1920 at quarter size."""
    g = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY).astype(np.float32)
    ed = _edge_map(frame)
    sat = cv2.cvtColor(frame, cv2.COLOR_RGB2HSV)[..., 1].astype(np.float32)
    if dark_text:  # dark letters need a light, plain ground
        tone = np.clip((175 - g) / 90, 0, 1) + np.clip((sat - 90) / 120, 0, 1) * 0.5
    else:  # gold letters: the design chose its ground; only avoid the brightest glare
        tone = np.clip((g - 235) / 20, 0, 1) * 0.5
    return cv2.GaussianBlur(np.clip(ed + tone * 0.8, 0, 1), (0, 0), 3)


def _place_in_calm(bg_path, start, pngs, dy, work, idx, fonts, mw, style_of, hold=False):
    """Moves the block of text up or down to the calmest open space of the background, away from frames,
    decorations and the people, and narrows a line that would still run onto a decorated edge."""
    texts = [(p, w, h, s) for p, w, h, s in pngs if s.get("type") not in ("image", "clip")]
    if not texts:
        return dy
    shot = work / f"bg{idx}.png"
    try:
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start + 0.8:.3f}", "-i", str(bg_path), "-frames:v", "1",
             "-vf", "scale=270:480", str(shot)])
        frame = np.asarray(Image.open(shot).convert("RGB"))
    except Exception:
        return dy
    dark = any(style_of(s) for _, _, _, s in texts)
    busy = _busy_map(frame, dark)
    for p, w, h, s in pngs:  # people and pictures count as busy
        if s.get("type") == "image" and not s.get("wash"):
            a = np.asarray(Image.open(p).convert("RGBA"))[..., 3]
            a = cv2.resize(a, (max(1, w // 4), max(1, h // 4))).astype(np.float32) / 255
            x0, y0 = int((s["x"] - w / 2) / 4), int((s["y"] - h / 2) / 4)
            ys, xs = slice(max(0, y0), min(480, y0 + a.shape[0])), slice(max(0, x0), min(270, x0 + a.shape[1]))
            sub = a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
            # people are never written over: a wide margin around them counts as fully busy
            busy[ys, xs] = np.maximum(busy[ys, xs], np.clip(cv2.dilate(sub, np.ones((11, 11), np.uint8)) * 2, 0, 1))
    pad = 34  # text images carry 40px of empty margin

    mid = (min(s["y"] for _, _, _, s in texts) + max(s["y"] for _, _, _, s in texts)) / 2

    def ypos(s, f):  # f < 1 draws the lines closer together around the middle of the block
        return mid + (s["y"] - mid) * f

    def boxes(shift, f=1.0):
        for p, w, h, s in texts:
            cy = ypos(s, f) + dy + shift
            yield (int((s["x"] - w / 2 + pad) / 4), int((cy - h / 2 + pad) / 4),
                   int((s["x"] + w / 2 - pad) / 4), int((cy + h / 2 - pad) / 4))

    def cost(shift, f=1.0):
        tot = area = 0.0
        worst = 0.0
        for x0, y0, x1, y1 in boxes(shift, f):
            if y0 < 22 or y1 > 466:
                return 9.0
            r = busy[y0:y1, max(0, x0):min(270, x1)]
            tot += float(r.sum())
            area += r.size
            worst = max(worst, float(r.mean()) if r.size else 0.0)
        # every line must sit in open space, not just most of them: a small label on the arch counts too
        # the customer chose higher or lower: stay near there unless that spot runs onto the picture
        return tot / max(area, 1) + 0.8 * worst + (0.0016 if hold else 0.00035) * abs(shift) + (1 - f) * 0.25

    c0 = cost(0)
    # where the open space is too short for the block, the lines may also come a little closer together
    best_c, shift, squeeze = c0, 0, 1.0
    def fits(f):  # drawn closer together, no two lines may touch
        spans = sorted((ypos(s, f) - h / 2 + 46, ypos(s, f) + h / 2 - 46) for _, _, h, s in texts)
        return all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))

    for f in (1.0, 0.9, 0.82):
        if f < 1.0 and not fits(f):
            break
        b = min(range(-760, 761, 8), key=lambda v: cost(v, f))
        c = cost(b, f)
        if c < best_c - 0.04:
            best_c, shift, squeeze = c, b, f
    if squeeze < 1.0:
        for k, (p, w, h, s) in enumerate(pngs):
            if s.get("type") not in ("image", "clip"):
                pngs[k] = (p, w, h, {**s, "y": ypos(s, squeeze)})
        texts = [(p, w, h, s) for p, w, h, s in pngs if s.get("type") not in ("image", "clip")]
    dy += shift
    # how much of the busiest line still sits on the picture (render_scene steps the sizes back if too much)
    _place_in_calm.last_worst = max((float(busy[max(0, y0):max(0, y1), max(0, x0):min(270, x1)].mean())
                                     for x0, y0, x1, y1 in boxes(shift, squeeze) if y1 > y0 and x1 > x0), default=0.0)
    # a line still touching a decorated edge (a pillar, flowers) gets a little narrower; never more than a
    # quarter smaller, so every word stays easy to read
    edges = cv2.GaussianBlur(_edge_map(frame), (0, 0), 3)
    for p, w, h, s in pngs:
        if s.get("type") == "image" and not s.get("wash"):
            a = np.asarray(Image.open(p).convert("RGBA"))[..., 3]
            a = cv2.resize(a, (max(1, w // 4), max(1, h // 4))).astype(np.float32) / 255
            x0, y0 = int((s["x"] - w / 2) / 4), int((s["y"] - h / 2) / 4)
            ys, xs = slice(max(0, y0), min(480, y0 + a.shape[0])), slice(max(0, x0), min(270, x0 + a.shape[1]))
            edges[ys, xs] = np.maximum(edges[ys, xs], a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0])
    for k, (p, w, h, s) in enumerate(pngs):
        if s.get("type") in ("image", "clip", "divider", "art") or "_text" not in s:
            continue
        cy = s["y"] + dy
        y0, y1 = max(0, int((cy - h / 2 + pad) / 4)), min(480, int((cy + h / 2 - pad) / 4))
        if y1 <= y0:
            continue
        col = edges[y0:y1].mean(0)
        cx = int(s["x"] / 4)
        l = r = cx
        while l > 0 and col[l - 1] < 0.35:
            l -= 1
        while r < 269 and col[r + 1] < 0.35:
            r += 1
        span = (r - l) * 4 - 24
        if w - 2 * pad > span >= 0.75 * (w - 2 * pad):
            size = s.get("_big") or s.get("_size") or s["size"]
            nw, nh = text_png(s["_text"], slot_font(fonts, s)[0], size, min(span, mw(s) or span), p, style_of(s),
                              bold=bool(s.get("_big")), wrap=bool(s.get("_two")))
            pngs[k] = (p, nw, nh, s)
    return dy


def ink_clip(png, out, fps, seed=0, seconds=1.6):
    """A picture that appears like watercolour spreading on paper: ragged patches grow until it is all there."""
    img = np.asarray(Image.open(png).convert("RGBA"), np.float32)
    h, w = img.shape[:2]
    rng = np.random.default_rng(seed)
    n = np.zeros((h, w), np.float32)
    for sc, wt in ((max(8, w // 6), 0.6), (max(4, w // 20), 0.3), (max(2, w // 60), 0.1)):
        small = rng.random((h // sc + 2, w // sc + 2)).astype(np.float32)
        n += cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC) * wt
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xs - w / 2) / w, (ys - h / 2) / h) * 1.4
    field = (r * 0.6 + (1 - n) * 0.6)
    field = (field - field.min()) / (field.max() - field.min() + 1e-6)  # 0 = first to fill, 1 = last
    rate = float(Fraction(fps))
    frames = int(round(seconds * rate))
    tmp = out.with_suffix("")
    tmp.mkdir(exist_ok=True)
    for f in range(frames):
        e = 1 - (1 - (f + 1) / frames) ** 2
        m = np.clip((e * 1.25 - field) / 0.12, 0, 1)
        m = cv2.GaussianBlur(m, (0, 0), 1.5)
        fr = img.copy()
        fr[..., 3] *= m
        Image.fromarray(fr.clip(0, 255).astype(np.uint8), "RGBA").save(tmp / f"{f:04d}.png")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", str(tmp / "%04d.png"), "-c:v", "libvpx-vp9",
         "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-deadline", "realtime", "-cpu-used", "8", str(out)])
    shutil.rmtree(tmp, ignore_errors=True)
    return out, seconds


def letters_clip(png, out, fps, seed=0):
    """The line's letters arrive one by one from in front of the screen: each starts large and blurred,
    then shrinks into place and sharpens (like a camera focusing). Returns (path, seconds)."""
    img = np.asarray(Image.open(png).convert("RGBA"), np.float32)
    h, w = img.shape[:2]
    col = img[..., 3].sum(0)
    ink = col > col.max() * 0.02
    # letters: runs of inked columns; joined script letters get cut into even pieces
    runs, x = [], 0
    while x < w:
        if ink[x]:
            x0 = x
            while x < w and ink[x]:
                x += 1
            runs.append((x0, x))
        x += 1
    pieces = []
    for a, b in runs:
        n = max(1, round((b - a) / max(18, h * 0.32)))
        edges = np.linspace(a, b, n + 1).astype(int)
        pieces += [(int(edges[k]), int(edges[k + 1])) for k in range(n)]
    if not pieces:
        pieces = [(0, w)]
    rate = float(Fraction(fps))
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(pieces))
    spread = min(0.9, 0.06 * len(pieces))
    delays = {int(k): spread * r / max(1, len(pieces) - 1) for r, k in enumerate(order)}
    per = 0.55
    total = spread + per + 0.05
    M = 160  # room for the big, blurred letters
    W2, H2 = w + 2 * M, h + 2 * M
    frames = int(round(total * rate))
    tmp = out.with_suffix("")
    tmp.mkdir(exist_ok=True)
    for f in range(frames):
        t = f / rate
        canvas = np.zeros((H2, W2, 4), np.float32)
        for k, (a, b) in enumerate(pieces):
            u = min(1.0, max(0.0, (t - delays[k]) / per))
            if u <= 0:
                continue
            e = 1 - (1 - u) ** 3
            strip = img[:, a:b].copy()
            sc = 1 + 1.4 * (1 - e)
            sig = 9 * (1 - e)
            sw, sh = max(1, int((b - a) * sc)), max(1, int(h * sc))
            st = cv2.resize(strip, (sw, sh), interpolation=cv2.INTER_LINEAR)
            if sig > 0.4:
                pm = st[..., :3] * (st[..., 3:4] / 255)
                pm = cv2.GaussianBlur(pm, (0, 0), sig)
                al = cv2.GaussianBlur(st[..., 3], (0, 0), sig)
                st = np.dstack([pm / np.maximum(al[..., None] / 255, 1e-3), al])
            st[..., 3] *= e
            cx, cy = M + (a + b) / 2, M + h / 2
            x0, y0 = int(cx - sw / 2), int(cy - sh / 2)
            xa, ya = max(0, x0), max(0, y0)
            xb, yb = min(W2, x0 + sw), min(H2, y0 + sh)
            if xb <= xa or yb <= ya:
                continue
            src = st[ya - y0:yb - y0, xa - x0:xb - x0]
            dst = canvas[ya:yb, xa:xb]
            sa = src[..., 3:4] / 255
            da = dst[..., 3:4] / 255
            na = sa + da * (1 - sa)
            dst[..., :3] = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
            dst[..., 3:4] = na * 255
        Image.fromarray(canvas.clip(0, 255).astype(np.uint8), "RGBA").save(tmp / f"{f:04d}.png")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", str(tmp / "%04d.png"), "-c:v", "libvpx-vp9",
         "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-deadline", "realtime", "-cpu-used", "8", str(out)])
    shutil.rmtree(tmp, ignore_errors=True)
    return out, total


def grow_clip(png, out, fps, seed=0):
    """Initials growing into the name: the first letter appears alone, large, in the middle; then it moves to its
    place while the other letters unfold out from behind it, one after another. Returns (path, seconds)."""
    img = np.asarray(Image.open(png).convert("RGBA"), np.float32)
    h, w = img.shape[:2]
    col = img[..., 3].sum(0)
    lim = col.max() * 0.02
    ink = np.nonzero(col > lim)[0]
    if len(ink) < 4:
        return letters_clip(png, out, fps, seed)
    x0, x1 = int(ink[0]), int(ink[-1]) + 1
    # the initial: the first letter (a gap after it, or about half the line height for joined script)
    gaps = [x for x in range(x0 + 1, x1) if col[x] <= lim < col[x - 1]]
    hs = h - 80  # the text's own height (text images carry 40px of margin)
    first_end = gaps[0] if gaps and gaps[0] - x0 < hs * 1.1 else min(x1, x0 + int(hs * 0.5))
    step = max(14, int(hs * 0.35))
    rest = [(a, min(a + step, x1)) for a in range(first_end, x1, step)]
    rate = float(Fraction(fps))
    total = 2.1
    M = 120
    W2, H2 = w + 2 * M, h + 2 * M
    tmp = out.with_suffix("")
    tmp.mkdir(exist_ok=True)

    def soft(strip, n=14):  # soft left and right edges for a piece cut out of joined script
        strip = strip.copy()
        sw = strip.shape[1]
        r = np.clip(np.minimum(np.arange(sw) + 1, sw - np.arange(sw)) / n, 0, 1).astype(np.float32)
        strip[..., 3] *= r[None, :]
        return strip

    def put(canvas, strip, cx, cy, sc, alpha, sig=0.0):
        sh, sw = strip.shape[:2]
        nw, nh = max(1, int(sw * sc)), max(1, int(sh * sc))
        st = cv2.resize(strip, (nw, nh), interpolation=cv2.INTER_LINEAR)
        if sig > 0.4:
            pm = cv2.GaussianBlur(st[..., :3] * (st[..., 3:4] / 255), (0, 0), sig)
            al = cv2.GaussianBlur(st[..., 3], (0, 0), sig)
            st = np.dstack([pm / np.maximum(al[..., None] / 255, 1e-3), al])
        st[..., 3] *= alpha
        xa, ya = int(cx - nw / 2), int(cy - nh / 2)
        xs, ys = max(0, xa), max(0, ya)
        xe, ye = min(W2, xa + nw), min(H2, ya + nh)
        if xe <= xs or ye <= ys:
            return
        src, dst = st[ys - ya:ye - ya, xs - xa:xe - xa], canvas[ys:ye, xs:xe]
        sa, da = src[..., 3:4] / 255, dst[..., 3:4] / 255
        na = sa + da * (1 - sa)
        dst[..., :3] = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(na, 1e-6)
        dst[..., 3:4] = na * 255

    first = img[:, x0:first_end].copy()
    if first_end < x1 and col[first_end] > lim:  # cut through a joined letter: fade the cut edge
        n = min(16, first_end - x0)
        first[:, -n:, 3] *= np.linspace(1, 0, n, dtype=np.float32)[None, :]
    home, mid = M + (x0 + first_end) / 2, W2 / 2
    for fno in range(int(round(total * rate))):
        t = fno / rate
        canvas = np.zeros((H2, W2, 4), np.float32)
        if t >= 2.0:  # settled: the whole name exactly as drawn
            canvas[M:M + h, M:M + w] = img
            Image.fromarray(canvas.clip(0, 255).astype(np.uint8), "RGBA").save(tmp / f"{fno:04d}.png")
            continue
        u1 = min(1.0, t / 0.6)  # the initial arrives, big, in the middle
        u2 = min(1.0, max(0.0, (t - 0.75) / 0.8))  # ... then moves to its place
        e1, e2 = 1 - (1 - u1) ** 3, (1 - np.cos(np.pi * u2)) / 2
        cx = mid + (home - mid) * e2
        for k, (a, b) in enumerate(rest):  # the other letters unfold out from behind it
            v = min(1.0, max(0.0, (t - 0.85 - 0.6 * k / max(1, len(rest))) / 0.55))
            if v <= 0:
                continue
            ev = 1 - (1 - v) ** 3
            put(canvas, soft(img[:, a:b], 6), cx + (M + (a + b) / 2 - home) * ev, M + h / 2, 0.6 + 0.4 * ev, ev)
        put(canvas, first, cx, M + h / 2, 1.0 + 0.5 * (1 - e2) - 0.15 * (1 - e1), e1, 6 * (1 - e1))
        Image.fromarray(canvas.clip(0, 255).astype(np.uint8), "RGBA").save(tmp / f"{fno:04d}.png")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", str(tmp / "%04d.png"), "-c:v", "libvpx-vp9",
         "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-deadline", "realtime", "-cpu-used", "8", str(out)])
    shutil.rmtree(tmp, ignore_errors=True)
    return out, total


def _date_parts(date):
    """("12", "FEB", "FRI", "2027") from texts like "FRI, 12 FEB 2027" or "12th February 2027"; None if unclear."""
    d = (date or "").strip()
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s*(\d{4})?", d, re.I) or \
        re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b,?\s*(\d{4})?", d, re.I)
    if not m:
        return None
    a, b, y = m.groups()
    day, mon = (a, b) if a.isdigit() else (b, a)
    if mon[:3].lower() not in _MONTHS:
        return None
    wd = re.match(r"\s*([A-Za-z]{3,9})\b", d)
    wd = wd.group(1).upper()[:3] if wd and wd.group(1)[:3].lower() not in _MONTHS else ""
    return day, mon[:3].upper(), wd, y or ""


def date_block_png(parts, time_text, fonts, size, max_w, path, look):
    """The date as a block: a big day number with the month and year under it, a thin line, then the weekday and
    the time on the right.   12 | FRIDAY
                            FEB 2027 | AFTER ASR"""
    day, mon, wd, year = parts
    ink = look.get("ink_colors") or {}
    col = lambda k: tuple(ink.get(k) or look.get("ink_color") or ()) or None
    tmp = Path(str(path) + "_parts")
    tmp.mkdir(exist_ok=True)
    pieces = {}
    for key, text, font, sz in (("day", day, "caps", int(size * 2.1)), ("mon", f"{mon} {year}".strip(), "caps", int(size * 0.62)),
                                 ("wd", {"MON": "MONDAY", "TUE": "TUESDAY", "WED": "WEDNESDAY", "THU": "THURSDAY",
                                         "FRI": "FRIDAY", "SAT": "SATURDAY", "SUN": "SUNDAY"}.get(wd, wd), "caps", int(size * 0.6)),
                                 ("time", time_text, "caps", int(size * 0.72))):
        if not text:
            continue
        q = tmp / f"{key}.png"
        text_png(text, fonts[font], sz, int(max_w * 0.55), q, col(font), bold=key == "day")
        pieces[key] = Image.open(q).convert("RGBA")
    pad, gap = 40, 34
    L = [pieces[k] for k in ("day", "mon") if k in pieces]
    R = [pieces[k] for k in ("wd", "time") if k in pieces]
    # images carry 40px of empty margin; stack them tighter
    def stack(ims):
        if not ims:
            return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        w = max(i.width for i in ims)
        h = sum(i.height - 2 * pad for i in ims) + 2 * pad + 10 * (len(ims) - 1)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        y = 0
        for i in ims:
            out.alpha_composite(i, ((w - i.width) // 2, y))
            y += i.height - 2 * pad + 10
        return out
    left, right = stack(L), stack(R)
    H = max(left.height, right.height)
    W = left.width + right.width + gap * 2 - 2 * pad
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(left, (0, (H - left.height) // 2))
    out.alpha_composite(right, (left.width - pad + gap * 2 - pad, (H - right.height) // 2))
    lc = col("caps") or (190, 150, 80)
    x = left.width - pad + gap - pad // 2
    ImageDraw.Draw(out).line([(x, pad + 6), (x, H - pad - 6)], fill=tuple(lc) + (230,), width=3)
    out.save(path)
    shutil.rmtree(tmp, ignore_errors=True)
    return out.size


def _blend_sizes(scene, b):
    """The scene with each enlarged line's size and place part-way back to the design's own (b=0: the original)."""
    def one(x):
        x = dict(x)
        if "_s0" in x:
            x["size"] = int(round(x["_s0"] + (x["size"] - x["_s0"]) * b))
        if "_y0" in x:
            x["y"] = int(round(x["_y0"] + (x["y"] - x["_y0"]) * b))
        return x
    return {**scene, "slots": [one(x) for x in scene["slots"]]}


def _clip_boxes(slots):
    """Where the moving pictures (e.g. the couple walking out of a doorway) sit: (x0, y0, x1, y1), with air."""
    out = []
    for x in slots or []:
        if x.get("type") == "clip" and x.get("size"):
            h = x["size"]
            w = x.get("width") or h * 0.62
            out.append((x.get("x", 540) - w / 2 - 12, x["y"] - h / 2 - 48, x.get("x", 540) + w / 2 + 12, x["y"] + h / 2))
    return out


def _pic_hits(path, s, w, h, box, air=48, side=12):
    """True when the painted part of a picture laid on the card (alpha) comes within `air` px above / `side` px
    beside the text box: the people and flowers themselves, not the clear parts of the picture file."""
    try:
        key = ("hits", str(path), os.stat(path).st_mtime_ns)
        A = _ink_box.cache.get(key)
        if A is None:
            A = np.asarray(Image.open(path).getchannel("A")) > 160
            _ink_box.cache[key] = A
    except Exception:
        return False
    x0p, y0p = s["x"] - w / 2, s["y"] - h / 2
    X0, X1 = int(max(0, box[0] - side - x0p)), int(min(A.shape[1], box[2] + side - x0p))
    Y0, Y1 = int(max(0, box[1] - x0p * 0 - y0p - 4)), int(min(A.shape[0], box[3] + air - y0p))
    if X1 <= X0 or Y1 <= Y0:
        return False
    return bool(A[Y0:Y1, X0:X1].any())


def _crowded(pngs, dy, clips=()):
    """True when a card's words overlap each other, a picture on the card, or the edge of the screen."""
    words, pics = [], list(_clip_boxes(clips))
    for p, w, h, s in pngs:
        if s.get("type") == "image" and not s.get("wash"):
            pics.append((p, s, w, h))  # tested against what is painted, not its outline (corner flowers)
        elif s.get("type") == "divider":
            continue
        elif "_text" in s or s.get("type") == "art":
            cy = s["y"] + dy
            ink = _ink_box(p)  # the letters (or the calligraphy) themselves, not the panel or shadow around them
            if ink:
                words.append((s["x"] - w / 2 + ink[0], cy - h / 2 + ink[1], s["x"] - w / 2 + ink[2],
                              cy - h / 2 + ink[3], s.get("type") == "art"))
                continue
            pad = 40 if "_text" in s else 8
            words.append((s["x"] - w / 2 + pad, cy - h / 2 + pad, s["x"] + w / 2 - pad, cy + h / 2 - pad,
                          s.get("type") == "art"))
    for k, a in enumerate(words):
        if a[1] < 10 or a[3] > 1910:
            return True
        for b in words[k + 1:]:
            # words keep clear of each other; and of calligraphy by at least 14 px (touching it counts)
            need = -14 if (a[4] != b[4]) else 6
            if min(a[2], b[2]) - max(a[0], b[0]) > 10 and min(a[3], b[3]) - max(a[1], b[1]) > need:
                return True
        for b in pics:
            if isinstance(b[0], (str, Path)) or hasattr(b[0], "suffix"):
                if _pic_hits(*b, a):
                    return True
                continue
            ix, iy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if ix > 0 and iy > 0:  # any touch of the people (with the air around them) counts
                return True
    return False


def _unstack(pngs, dy, gap=8, keep_top=False):
    """Moves a card's lines apart just enough that none touches the next, keeping the block's middle where it was."""
    rows = []
    for i, (p, w, h, s) in enumerate(pngs):
        if s.get("type") in ("image", "clip") or s.get("wash"):
            continue
        cy = s["y"] + dy
        ink = _ink_box(p) if "_text" in s else None
        if ink:  # where the letters really are, loops and tails included
            rows.append([s["y"], cy - h / 2 + ink[1], cy - h / 2 + ink[3], i])
            continue
        pad = 40 if "_text" in s else 8
        rows.append([s["y"], cy - h / 2 + pad, cy + h / 2 - pad, i])
    if len(rows) < 2:
        return pngs
    rows.sort(key=lambda r: r[0])  # in the card's own order
    moved, push = {}, 0.0
    prev_bottom = None
    for _, top, bottom, i in rows:
        if prev_bottom is not None and top + push < prev_bottom + gap:
            push = prev_bottom + gap - top
        moved[i] = push
        prev_bottom = bottom + push
    back = 0 if keep_top else (max(moved.values()) + min(moved.values())) / 2  # keep the block centred
    out = list(pngs)
    for i, m in moved.items():
        p, w, h, s = out[i]
        out[i] = (p, w, h, {**s, "y": s["y"] + m - back})
    return out


# ---------------------------------------------------------------------------- quality: check and correct
SAFE = (54, 96, 1026, 1824)  # x0, y0, x1, y1: the part of a 9:16 phone screen no app bar or caption covers


def _rel_lum(rgb):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _ratio(a, b):
    la, lb = sorted((_rel_lum(a), _rel_lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _frame_at(bg_path, t, work, tag):
    shot = work / f"qa_{tag}.png"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(bg_path), "-frames:v", "1",
         "-vf", "scale=1080:1920", str(shot)])
    return np.asarray(Image.open(shot).convert("RGB"), np.float32)


def _better_colour(c, bg, need):
    """The theme colour made darker (on light backgrounds) or lighter toward ivory and champagne (on dark ones)
    until it reads; None if even the furthest step doesn't."""
    ivory = np.array([250, 242, 226], np.float32)
    # push the ink further the way it already differs from the picture (dark ink darker, light ink lighter): a
    # maroon line over saffron stays maroon rather than flipping to ivory with a dark glow; the other way only
    # if that cannot reach the contrast needed
    darker_first = _rel_lum(tuple(c)) < _rel_lum(bg)
    c = np.array(c, np.float32)
    for darker in (darker_first, not darker_first):
        for t in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
            cand = c * (1 - t) if darker else c + (ivory - c) * t
            cand = tuple(int(v) for v in np.clip(cand, 0, 255))
            if _ratio(cand, bg) >= need:
                return cand
    return None


def _ink_box(path):
    """(left, top, right, bottom) of the visible letters inside a text picture, from its alpha; the
    picture itself carries a clear margin (for the glow), so its size is not where the letters are."""
    try:
        st = os.stat(path)
        key = (str(path), st.st_mtime_ns)
        if key not in _ink_box.cache:
            a = np.asarray(Image.open(path).getchannel("A"))
            ys, xs = np.nonzero(a > 160)  # the letters (a soft panel or shadow stays fainter than this)
            _ink_box.cache[key] = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())) if len(xs) else None
        return _ink_box.cache[key]
    except Exception:
        return None


_ink_box.cache = {}


def quality_pass(tpl, tdir, scene, start, dur, pngs, dy, fonts, mw, style_of, work, idx):
    """Looks at the card as it will really be drawn (its words over two frames of its own background) and:
    keeps every line inside the phone's safe area, gives any line that doesn't stand out from what is behind
    it a colour that does (in the same family: darker or lighter) and, on a busy background, a soft glow;
    then scores the card out of 100 (typography 20, placement 20, background 20, readability 15, animation 15,
    consistency 10). Critical failures (lines on top of each other, words cut off, unreadable contrast,
    letters the font can't show) are listed so they can't pass unnoticed."""
    global _HALO_SOFT
    _HALO_SOFT = float(tpl.get("text_halo", 0))
    fps = Fraction(tpl["fps"])
    bg_path = tdir / (scene.get("background_override") or tpl["background"])
    issues, critical = [], []
    score = {"typography": 20, "placement": 20, "background": 20, "readability": 15, "animation": 15,
             "consistency": 10}

    def boxes(ps, d):
        for k, (p, w, h, s) in enumerate(ps):
            if s.get("type") in ("image", "clip") or s.get("wash") or s.get("pop"):
                continue
            cy = s["y"] + d
            ink = _ink_box(p) if "_text" in s else None
            if ink:  # where the letters really are
                yield k, (s["x"] - w / 2 + ink[0], cy - h / 2 + ink[1], s["x"] - w / 2 + ink[2], cy - h / 2 + ink[3]), s
                continue
            pad = 40 if "_text" in s else 8
            yield k, (s["x"] - w / 2 + pad, cy - h / 2 + pad, s["x"] + w / 2 - pad, cy + h / 2 - pad), s

    # 1. safe area: the block of words moves inside it when it can
    bx = [b for _, b, _ in boxes(pngs, dy)]
    if bx:
        top, bot = min(b[1] for b in bx), max(b[3] for b in bx)
        move = 0
        if top < SAFE[1] and bot + (SAFE[1] - top) <= SAFE[3]:
            move = SAFE[1] - top
        elif bot > SAFE[3] and top - (bot - SAFE[3]) >= SAFE[1]:
            move = SAFE[3] - bot
        if move:
            dy += move
            issues.append(f"moved {int(move):+d}px into the safe area")
    # lines that touch: opened up just enough, in their own order (the block stays centred)
    def touching(ps, d, gap, rel=0.0):
        """Two lines closer than gap px, or than rel x the smaller line's height (cramped, not just overlapping)."""
        bb = sorted(((b, s) for _, b, s in boxes(ps, d) if "_text" in s), key=lambda t: t[1]["y"])
        for (a, sa), (c, sc_) in zip(bb, bb[1:]):
            ha = (a[3] - a[1]) / (sa["_text"].count("\n") + 1)
            hc = (c[3] - c[1]) / (sc_["_text"].count("\n") + 1)
            if min(a[2], c[2]) - max(a[0], c[0]) > 10 and c[1] - a[3] < max(gap, rel * min(ha, hc)):
                return True
        return False
    if touching(pngs, dy, 6, 0.32) and not scene.get("fit_box"):  # a fitted space (a plaque) is set out already
        hs = [(b[3] - b[1]) / (s["_text"].count("\n") + 1) for _, b, s in boxes(pngs, dy) if "_text" in s]
        pngs = _unstack(pngs, dy, gap=int(max(16, 0.38 * min(hs))),
                        keep_top=not scene.get("auto_place", tpl.get("auto_place", True)))
        issues.append("lines spaced apart")
    # lines wider than the safe area are redrawn narrower
    for k, b, s in list(boxes(pngs, dy)):
        if "_text" in s and (b[0] < SAFE[0] or b[2] > SAFE[2]):
            p, w, h, _ = pngs[k]
            room = int(2 * min(s["x"] - SAFE[0], SAFE[2] - s["x"]))
            size = s.get("_big") or s.get("_size") or s["size"]
            nw, nh = text_png(s["_text"], slot_font(fonts, s)[0], size, room, p, style_of(s), wrap=bool(s.get("_two")))
            pngs[k] = (p, nw, nh, s)
            issues.append(f"'{s['_text'][:18]}' narrowed to fit the screen")

    # 2. contrast against the real background (two moments, the harder one counts)
    # the background as it is while the words are on screen (doors that open first are dark at the start)
    t_in = min([float(x["in"] / fps) for _, _, _, x in pngs if "_text" in x and x.get("in") is not None] or [0.0])
    # (a card that moves with its words: both looks are taken while the words are first read, where the card stands)
    t_two = max(0.8, t_in + 0.6) + 0.5 if scene.get("track") else float(dur) * 0.7
    frames = [_frame_at(bg_path, float(start) + max(0.8, t_in + 0.6), work, f"{idx}a"),
              _frame_at(bg_path, float(start) + t_two, work, f"{idx}b")]
    for p, w, h, s in pngs:  # a wash (a darkened sky, a soft light) is part of what the words sit on
        if s.get("wash"):
            try:
                wa = np.asarray(Image.open(p).convert("RGBA"), np.float32)
                x0, y0 = int(round(s["x"] - w / 2)), int(round(s["y"] - h / 2))
                ys, xs = slice(max(0, y0), min(1920, y0 + wa.shape[0])), slice(max(0, x0), min(1080, x0 + wa.shape[1]))
                part = wa[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
                al = part[..., 3:] / 255
                frames = [f.copy() for f in frames]
                for f in frames:
                    f[ys, xs] = (f[ys, xs] * (1 - al) + part[..., :3] * al).astype(f.dtype)
            except Exception as e:
                log("wash not counted in the check:", e)
    busy = [cv2.GaussianBlur(_edge_map(cv2.resize(f, (270, 480)).astype(np.uint8)), (0, 0), 2) for f in frames]
    # decoration by colour as well as by detail: soft pale roses and leaves have gentle edges, so the detail map
    # alone calls them calm; anything far from the card's own paper colour (measured where the words go) counts
    tb = [bx_ for _, bx_, s_ in boxes(pngs, dy) if "_text" in s_]
    fb_ = scene.get("fit_box")
    ry0, ry1 = (fb_[0], fb_[1]) if fb_ else ((min(b_[1] for b_ in tb), max(b_[3] for b_ in tb)) if tb else (600, 1300))
    deco = []
    for f in frames:
        q = cv2.resize(f, (270, 480)).astype(np.float32)
        ref = np.median(q[max(0, int(ry0) // 4):max(1, int(ry1) // 4), 70:200].reshape(-1, 3), 0)
        d = np.linalg.norm(q - ref, axis=2)
        # a colour change counts as decoration only where something is drawn (edges nearby): a soft glow or
        # gradient across a plain background is not decoration, flowers and garlands are
        drawn = cv2.dilate((cv2.GaussianBlur(_edge_map(q.astype(np.uint8)), (0, 0), 1.5) > 0.3).astype(np.uint8),
                           np.ones((7, 7), np.uint8)) > 0
        deco.append(cv2.GaussianBlur(((d > 48) & drawn).astype(np.float32), (0, 0), 1.2))
    busy = [np.maximum(bm, dm) for bm, dm in zip(busy, deco)]
    # lines whose ends run onto decoration at the sides (garlands, leaves, pillars) are drawn narrower, so they
    # stay in the calm space the picture leaves for them; a line with too little calm room keeps its size and is
    # helped by the contrast step below instead
    narrowed, narrow_to = 0, {}
    for k, b, s in list(boxes(pngs, dy)):
        if "_text" not in s:
            continue
        y0q, y1q = int(max(0, b[1]) // 4), int(min(1919, b[3]) // 4) + 1
        # each band of the line on its own (the last line of a block meets the flowers first), not the average
        bands = [(r, min(y1q, r + 10)) for r in range(y0q, max(y0q + 1, y1q), 10)]
        prof = np.max([m[r0:r1].mean(0) for m in busy for r0, r1 in bands if r1 > r0], 0)
        prof = np.convolve(prof, np.ones(3) / 3, "same")
        cx = int(min(269, max(0, s["x"] // 4)))
        if prof[cx] > 0.35:
            continue  # the middle itself is detailed (a starry sky): the contrast step looks after it
        lft = rgt = cx
        while lft > 0 and prof[lft - 1] < 0.35:
            lft -= 1
        while rgt < len(prof) - 1 and prof[rgt + 1] < 0.35:
            rgt += 1
        half = min(cx - lft, rgt - cx) * 4 - 44  # a clear margin from the decoration, not just not touching
        if b[0] >= s["x"] - half and b[2] <= s["x"] + half:
            continue
        if 2 * half < 0.6 * (b[2] - b[0]):
            continue  # far too little room: smaller letters would not help
        p, w, h, _ = pngs[k]
        size = s.get("_big") or s.get("_size") or s["size"]
        two = bool(s.get("_two"))
        is_when = any(k in s.get("text", "") for k in ("{date}", "{time}", "_date_line}", "_time_line}"))
        if 2 * half < 0.8 * (b[2] - b[0]) and (is_when or len(s["_text"].split()) < 3 or s.get("_two")):
            continue  # it would have to shrink by more than a fifth: it keeps its size (a soft panel helps instead)
        if not two and not is_when and len(s["_text"].split()) >= 3 and len(s["_text"]) > 12 \
                and 2 * half < 0.9 * (b[2] - b[0]) \
                and not _is_script(slot_font(fonts, s)[0]):
            two = True  # 'PEARL PALACE / FUNCTION HALL': two lines at its own size rather than one much smaller
        nw, nh = text_png(s["_text"], slot_font(fonts, s)[0], size, int(2 * half), p, style_of(s), wrap=two)
        pngs[k] = (p, nw, nh, {**s, "_two": two})
        narrowed += 1
        if s.get("text"):
            narrow_to[s["text"]] = int(2 * half)
    if narrowed:
        issues.append(f"{narrowed} line(s) kept clear of the side decoration")
        pngs = _unstack(pngs, dy, gap=24 if scene.get("fit_box") else 16, keep_top=True)  # a wrapped line pushes the rest down
        fb = scene.get("fit_box")
        if fb:  # a wrapped line made the block taller: move it back up into its space if there is room
            ext = [(s["y"] + dy - h / 2 + _ink_box(p)[1], s["y"] + dy - h / 2 + _ink_box(p)[3])
                   for p, w, h, s in pngs if "_text" in s and _ink_box(p) and s["y"] >= fb[0] - 60]
            if ext:
                top, bot = min(a for a, _ in ext), max(b for _, b in ext)
                up = min(max(0.0, bot - fb[1] + 2), max(0.0, top - fb[0]))
                if up > 0:
                    pngs = [(p, w, h, {**s, "y": s["y"] - up}) if s.get("type") not in ("image", "clip")
                            and not s.get("wash") and s["y"] >= fb[0] - 60 else (p, w, h, s) for p, w, h, s in pngs]

    worst_ratio, fixed = 99.0, 0
    for k, b, s in list(boxes(pngs, dy)):
        if "_text" not in s:
            continue
        x0, y0, x1, y1 = (int(max(0, b[0])), int(max(0, b[1])), int(min(1080, b[2])), int(min(1920, b[3])))
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        st = style_of(s)
        col = st if st else GOLD_FLAT
        bgs = [tuple(np.median(f[y0:y1, x0:x1].reshape(-1, 3), 0)) for f in frames]
        bg = min(bgs, key=lambda c: _ratio(col, c))
        r = _ratio(col, bg)
        busyness = max(float(m[y0 // 4:y1 // 4 + 1, x0 // 4:x1 // 4 + 1].mean()) for m in busy)
        size = s.get("_big") or s.get("_size") or s["size"]
        need = 3.0 if size >= 70 else 4.0
        if r >= need and (busyness < 0.45 or (r >= need + 1.5 and size >= 70)):
            worst_ratio = min(worst_ratio, r)
            if s.get("_halo"):  # a glow an earlier pass gave it is no longer needed (e.g. a panel now behind it)
                p, w, h, _ = pngs[k]
                nw, nh = text_png(s["_text"], slot_font(fonts, s)[0], size, max(40, w - 78), p, col,
                                  wrap=bool(s.get("_two")))
                pngs[k] = (p, nw, nh, {**s, "_halo": None})
            continue
        new = _better_colour(col, bg, need) if r < need else col
        light_bg = _rel_lum(bg) > 0.22  # mid-bright pictures (saffron, gold) count as light: dark ink reads best
        halo = None
        if new is None or (busyness >= 0.45 and (_ratio(new, bg) < need + 1.5 or size < 70)):
            new = new or (_better_colour(col, bg, 2.2) or ((60, 30, 30) if light_bg else (250, 242, 226)))
            # still hard to read: a soft glow of the opposite tone to the letters themselves (a dark glow behind
            # light letters, a light glow behind dark ones), never a dark box on a bright picture
            halo = (252, 246, 236) if _rel_lum(new) < 0.25 else (24, 16, 12)
            if _HALO_SOFT <= 0:
                halo = None
        p, w, h, _ = pngs[k]
        nw, nh = text_png(s["_text"], slot_font(fonts, s)[0], size, max(40, w - 78), p, new,
                          wrap=bool(s.get("_two")), halo=halo)
        pngs[k] = (p, nw, nh, {**s, "color": list(new), "_halo": halo})
        fixed += 1
        bg_eff = halo if halo else bg
        worst_ratio = min(worst_ratio, _ratio(new, bg_eff) if halo else _ratio(new, bg))
    if fixed:
        issues.append(f"{fixed} line(s) recoloured for contrast")
    if worst_ratio < 3.0:
        score["background"] -= 10
    elif worst_ratio < 4.5:
        score["background"] -= 4
    if worst_ratio < 2.0:
        critical.append(f"contrast {worst_ratio:.1f}:1")

    # 3a. no line sits on decoration (flowers, leaves, a frame): the colour map, around the letters themselves
    on_deco = []
    for k, b, s in boxes(pngs, dy):
        if "_text" not in s and not (s.get("type") == "art" and not s.get("wash")):
            continue  # (calligraphy counts too: a dove or a flower across "Barakallah" is as bad as across a name)
        # the ends of a line are where flowers creep in: each end (its last ~12%, plus a little air) is measured
        # on its own, as well as the whole line
        y0, y1 = int(max(0, b[1] - 6)) // 4, int(min(1919, b[3] + 6)) // 4 + 1
        ew = max(40, 0.12 * (b[2] - b[0]))
        wins = [(b[0] - 28, b[0] + ew), (b[2] - ew, b[2] + 28), (b[0] - 16, b[2] + 16)]
        share = 0.0
        for (wa, wb), lim in zip(wins, (0.08, 0.08, 0.10)):
            x0, x1 = int(max(0, wa)) // 4, int(min(1079, wb)) // 4 + 1
            if x1 > x0 and y1 > y0:
                share = max(share, max(float((dm[y0:y1, x0:x1] > 0.5).mean()) for dm in deco) / lim * 0.12)
        if share > 0.12:
            on_deco.append(s["_text"].split("\n")[0][:18] if "_text" in s else "calligraphy")
    if on_deco:
        score["background"] -= 10
        critical.append("on decoration: " + ", ".join(f"'{t}'" for t in on_deco))

    # 3. placement: overlaps, cut-off words, safe area
    if _crowded(pngs, dy, scene.get("slots")) or touching(pngs, dy, 2):
        score["placement"] -= 12
        critical.append("lines overlap each other or a picture")
    for k, b, s in boxes(pngs, dy):
        if b[0] < 0 or b[2] > 1080 or b[1] < 0 or b[3] > 1920:
            critical.append(f"'{s.get('_text', s.get('type', ''))[:18]}' cut off at the edge")
            score["placement"] -= 8
        elif b[1] < SAFE[1] or b[3] > SAFE[3] or b[0] < SAFE[0] or b[2] > SAFE[2]:
            score["placement"] -= 2
            issues.append(f"'{s.get('_text', s.get('type', ''))[:18]}' outside the safe area")
    fb = scene.get("fit_box")
    if fb:
        for k, b, s in boxes(pngs, dy):
            if s["y"] >= fb[0] - 60 and (b[1] < fb[0] - 4 or b[3] > fb[1] + 4):
                if scene.get("_auto_box"):
                    # a measured open band (or a block allowed to run on below it) is not a drawn frame: running a
                    # little past it is a note; the decoration and overlap checks still guard what is really there
                    score["placement"] -= 3
                    issues.append(f"'{s.get('_text', '')[:18]}' a little past the open space")
                else:
                    score["placement"] -= 10
                    critical.append(f"'{s.get('_text', '')[:18]}' outside its frame")
    on_picture = getattr(_place_in_calm, "last_worst", 0.0) or 0.0
    if on_picture == on_picture and on_picture > 0.6:
        score["placement"] -= 4
        issues.append("some words sit on detailed parts of the picture")

    # 4. typography: missing letters, number of fonts, sizes in order (names biggest)
    used, missing = set(), []
    for k, b, s in boxes(pngs, dy):
        if "_text" in s:
            fp = slot_font(fonts, s)[0]
            used.add(fp.name)
            if not ARABIC.search(s["_text"]):
                miss = _missing_glyphs(fp, s["_text"])
                if miss and all(_missing_glyphs(FONTS / n, s["_text"]) for n in ("EBGaramond-VF.ttf",)):
                    missing += miss
    if missing:
        score["typography"] -= 10
        critical.append("letters no font can show: " + "".join(sorted(set(missing)))[:12])
    if len(used) > 3:
        score["consistency"] -= 4
        issues.append(f"{len(used)} fonts on one card")

    # 5. readability: no line smaller than a phone can show clearly
    small = 0
    for k, b, s in boxes(pngs, dy):
        if "_text" in s:
            lines = s["_text"].count("\n") + 1
            if (b[3] - b[1]) / lines < 30:
                small += 1
    if small:
        score["readability"] -= min(9, 3 * small)
        issues.append(f"{small} line(s) small on a phone")

    # 6. animation: every line on screen long enough to read
    texts = [s for _, _, s in boxes(pngs, dy) if "_text" in s]
    if texts:
        last = max(float((s.get("in", 0) + s.get("dur", 22)) / fps) for s in texts)
        fo = float(tpl.get("text_fade_out_frames", 14) / fps)
        hold = float(dur) - fo - last
        need = 2.5 if len(texts) >= 4 else 1.8
        if hold < need:
            score["animation"] -= 8 if hold < need / 2 else 4
            issues.append(f"words fully shown for {hold:.1f}s")
    total = sum(max(0, v) for v in score.values())
    return pngs, dy, {"scene": scene.get("id"), "score": total, "parts": score, "issues": issues, "narrow": narrow_to,
                      "critical": critical}


_SMALL_WORDS = {"of", "the", "and", "at", "in", "on", "to", "by", "for", "near", "opp", "opp."}


def _title_case(text):
    """'CHANDRAYANGUTTA FLYOVER, HASHAMABAD' -> 'Chandrayangutta Flyover, Hashamabad': quieter than capitals for the
    small lines (addresses, the Hijri date); words with digits and short joining words stay as they read best."""
    out = []
    for i, w in enumerate(re.split(r"(\s+)", text)):
        core = re.sub(r"[^A-Za-z]", "", w)
        if not core or w.isspace():
            out.append(w)
        elif re.search(r"\d", w):
            out.append(w.lower())  # 1ST -> 1st, 11TH -> 11th, 8:30 PM stays readable below
        elif i and core.lower() in _SMALL_WORDS:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:].lower())
    return re.sub(r"\b(am|pm)\b", lambda m: m.group(1).upper(), "".join(out), flags=re.I)


def _split_long_date(scene, fmt):
    """A long date ('FRIDAY, 11TH DECEMBER 2026 (1ST RAJJAB, 1448 HIJRI)' with 'AFTER ISHA, DINNER FOLLOWS') is not
    crammed into one wrapped line: the date, the Hijri date (smaller, in the text font) and the time each get a
    calm line of their own. Short dates are left as the design sets them."""
    date, time_ = fmt["date"].strip(), fmt["time"].strip()
    slots = scene.get("slots", [])
    di = next((i for i, x in enumerate(slots) if x.get("text") == "{date}"), None)
    if not date or di is None:
        return scene
    m = re.search(r"\(([^)]*)\)", date)
    hijri = m.group(1).strip() if m and re.search(r"hijri|\b1[34]\d\d\b|rajab|rajjab|shaban|ramadan|shawwal|"
                                                    r"muharram|safar|rabi|jumad|zil|dhul", m.group(1), re.I) else ""
    greg = re.sub(r"\s*\([^)]*\)\s*", " ", date).strip(" ,") if hijri else date
    if not hijri and len(date) + len(time_) <= 26:
        return scene
    d = slots[di]
    size = d.get("size", 50)
    fmt["_date_line"], fmt["_hijri_line"], fmt["_time_line"] = greg, _title_case(hijri) if hijri else "", time_
    new = [{**d, "text": "{_date_line}", "size": int(size * 0.86)}]
    step = int(size * 0.95)
    y = d["y"]
    if hijri:
        y += step
        new.append({**d, "text": "{_hijri_line}", "font": "serif", "size": int(size * 0.74), "y": y,
                    "in": d.get("in", 0) + 4})
    if time_:
        y += step
        new.append({**d, "text": "{_time_line}", "size": int(size * 0.7), "y": y, "in": d.get("in", 0) + 8})
    grow = y - d["y"]
    out = []
    for i, x in enumerate(slots):
        if i == di:
            out += new
        elif x.get("text") == "{time}":
            continue  # on its own line now
        elif x.get("y", 0) > d["y"] and x.get("type") not in ("image", "clip") and not x.get("wash"):
            out.append({**x, "y": x["y"] + grow})
        else:
            out.append(x)
    return {**scene, "slots": out}


OPEN_SPACE = os.environ.get("INVITE_OPEN_SPACE", "1") != "0"


def _known_open_space(tpl, tdir, scene, start, dur, pngs, work, idx, name):
    """Each card's open space (sky, plaster, the inside of an arch: where the picture, its flowers, people and
    lights leave room), measured once per design and background moment and kept in the design's
    open_space.json; None when the card has none worth using."""
    bg = scene.get("background_override") or tpl["background"]
    pics = sorted(f"{x.get('src', '')}@{x.get('x')},{x.get('y')},{x.get('size')}" for x in scene.get("slots", [])
                  if x.get("type") in ("image", "clip") and not x.get("wash"))
    key = f"v2|{scene.get('id')}|{bg}|{float(start):.2f}|{'+'.join(pics)}"
    path = tdir / "open_space.json"
    try:
        known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        known = {}
    if key in known:
        band = known[key]
    else:
        try:
            # measured for the space itself, not today's longest line (lines then wrap to its width)
            band = _open_band(tdir / bg, start, dur, pngs, work, idx, clip_slots=scene.get("slots"), cap_w=600)
        except Exception as e:
            log("could not measure the open space:", e)
            return None
        band = [int(v) for v in band] if band else None
        if band and band[1] - band[0] < 260:
            band = None  # a thin strip is no place for a card's words
        known[key] = band
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(known, indent=1), encoding="utf-8")
            os.replace(tmp, path)
        except Exception:
            pass
    return band


def _open_band(bg_path, start, dur, pngs, work, idx, min_w=520, clip_slots=(), cap_w=980):
    """[top, bottom] of the tallest calm band across the middle of the card: where the picture (both moments
    the check looks at), its decoration and any picture laid on the card (the couple) leave at least min_w px
    of open space around the centre. Used to fit words that a design placed on flowers or on the couple."""
    t_in = min([float(x["in"]) / 30 for _, _, _, x in pngs if "_text" in x and x.get("in") is not None] or [0.0])
    frames = [_frame_at(bg_path, float(start) + max(0.8, t_in + 0.6), work, f"{idx}ba"),
              _frame_at(bg_path, float(start) + float(dur) * 0.7, work, f"{idx}bb")]
    mask = np.zeros((480, 270), np.float32)
    for f in frames:  # averaged over the two moments: a falling petal does not close the space
        q = cv2.resize(f, (270, 480)).astype(np.float32)
        edge = cv2.GaussianBlur(_edge_map(q.astype(np.uint8)), (0, 0), 2) > 0.6  # clear drawing, not paper texture
        # each row against its own paper colour (the middle of that row, smoothed down the card): a soft gradient
        # from the top to the bottom of a painting is not decoration, flowers and pillars are
        ref = cv2.GaussianBlur(np.median(q[:, 100:170], axis=1)[:, None, :], (1, 0), sigmaX=0, sigmaY=6)
        drawn = cv2.dilate((cv2.GaussianBlur(_edge_map(q.astype(np.uint8)), (0, 0), 1.5) > 0.3).astype(np.uint8),
                           np.ones((7, 7), np.uint8)) > 0
        deco = (np.linalg.norm(q - ref, axis=2) > 48) & drawn  # drawn things, not a soft glow
        mask += (edge | deco).astype(np.float32) / len(frames)
    for p, w, h, s in pngs:  # pictures laid on the card count as taken: what is painted, with air above heads
        if s.get("type") == "image" and not s.get("wash"):
            try:
                A = np.asarray(Image.open(p).getchannel("A").resize((max(1, int(w) // 4), max(1, int(h) // 4)),
                                                                    Image.BOX))
                A = (A > 40).astype(np.uint8)  # a thin edge (a turban's top) still counts after shrinking
                A = np.pad(A, ((16, 0), (0, 0)))  # room above the picture for the air above the heads
                A = cv2.dilate(A, np.ones((17, 7), np.uint8), anchor=(3, 0)).astype(np.float32)  # grows ~64 px upward
            except Exception:
                A = np.ones((max(1, int(h) // 4), max(1, int(w) // 4)), np.float32)
            x0, y0 = int((s["x"] - w / 2) // 4), int((s["y"] - h / 2) // 4) - (A.shape[0] - max(1, int(h) // 4))
            ys, xs = max(0, -y0), max(0, -x0)
            y1, x1 = min(480, y0 + A.shape[0]), min(270, x0 + A.shape[1])
            if y1 > max(0, y0) and x1 > max(0, x0):
                sub = A[ys:ys + y1 - max(0, y0), xs:xs + x1 - max(0, x0)]
                # people: any painted pixel takes the row (as strict as the check), marked with 2
                mask[max(0, y0):y1, max(0, x0):x1] = np.maximum(mask[max(0, y0):y1, max(0, x0):x1], sub * 2)
    # as wide as the widest line of the card (a long title next to a moon needs its whole width open)
    widest = max([(_ink_box(p)[2] - _ink_box(p)[0]) for p, w, h, s in pngs
                  if "_text" in s and _ink_box(p)] or [0])
    min_w = int(min(cap_w, max(min_w, widest + 40)))
    for X0, Y0, X1, Y1 in _clip_boxes(clip_slots):
        mask[int(max(0, Y0) // 4):int(min(1919, Y1) // 4), int(max(0, X0) // 4):int(min(1079, X1) // 4)] = 2.0
    found = []
    for width in (min_w, min_w - 80, min_w - 140):  # a narrower band (an arch's top) is fine for short lines
        band = _tallest_run(mask, width)
        if band:
            found.append(band + [width])  # [top, bottom, width]: the lines must then fit that width too
            if band[1] - band[0] >= 620:
                return band + [width]
    return max(found, key=lambda b: b[1] - b[0]) if found else None


def _tallest_run(mask, width):
    half = width // 8  # quarter-size columns either side of the centre
    ok = np.zeros(480, bool)
    for r in range(SAFE[1] // 4, SAFE[3] // 4):
        row = mask[r, max(0, 135 - half - 4):135 + half + 4]
        ok[r] = float(np.minimum(row, 1).mean()) <= 0.06 and float(row.max()) < 2
    best, cur = None, None
    gap = 0
    for r in range(480):
        if ok[r]:
            cur = [r, r] if cur is None else [cur[0], r]
            gap = 0
        elif cur is not None:
            gap += 1
            if gap > 10:  # a short break (a falling petal, a sparkle: under ~40 px) does not end the band
                if best is None or cur[1] - cur[0] > best[1] - best[0]:
                    best = cur
                cur, gap = None, 0
    if cur is not None and (best is None or cur[1] - cur[0] > best[1] - best[0]):
        best = cur
    if not best or (best[1] - best[0]) * 4 < 300:
        return None
    return [best[0] * 4 + 20, best[1] * 4 - 20]


def _add_text_panel(pngs, dy, scene, style_of, work, idx, tpl, tdir, start, dur, fonts, mw):
    """A soft panel behind the whole block of words (light under dark ink, deep under light ink)."""
    boxes = []
    first_text = None
    for p, w, h, s in pngs:
        if s.get("type") in ("image", "clip") or s.get("wash"):
            continue
        ink = _ink_box(p) if "_text" in s else None
        ink = ink or (8, 8, w - 8, h - 8)
        cy, x0 = s["y"] + dy, s["x"] - w / 2
        boxes.append((x0 + ink[0], cy - h / 2 + ink[1], x0 + ink[2], cy - h / 2 + ink[3]))
        if first_text is None and "_text" in s:
            first_text = s
    if not boxes:
        return pngs, dy, render_scene.last_qa
    X0, Y0 = int(max(20, min(b[0] for b in boxes) - 40)), int(max(20, min(b[1] for b in boxes) - 30))
    X1, Y1 = int(min(1060, max(b[2] for b in boxes) + 40)), int(min(1900, max(b[3] for b in boxes) + 30))
    # the panel follows the picture, not the ink: a light picture gets a light panel (the check then darkens the
    # ink to read on it), a dark one a deep panel
    bgf = _frame_at(tdir / (scene.get("background_override") or tpl["background"]), float(start) + float(dur) * 0.5,
                    work, f"{idx}pn")
    # the picture's own colour where the words are (its paper, its night sky), a little lighter or deeper, so
    # the panel reads as a soft haze of the same picture rather than a box laid on it
    med = np.median(bgf[Y0:Y1, X0:X1].reshape(-1, 3), 0)
    light = _rel_lum(tuple(med)) > 0.25
    col = tuple(int(v) for v in (med + (255 - med) * 0.78 if light else med * 0.75))
    A = np.zeros((1920, 1080), np.float32)
    # an oval glow rather than a box: full behind the words, fading softly well past them
    yy, xx = np.mgrid[0:1920, 0:1080].astype(np.float32)
    cx, cy, rx, ry = (X0 + X1) / 2, (Y0 + Y1) / 2, (X1 - X0) / 2 + 30, (Y1 - Y0) / 2 + 30
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    A = np.clip((1.25 - d) / 0.45, 0, 1)  # full inside, fading out over the last part of the oval
    # and fully behind every line, a little past its ends, before it fades
    A = np.maximum(A, cv2.GaussianBlur(((xx >= X0 - 40) & (xx <= X1 + 40) & (yy >= Y0 - 20) & (yy <= Y1 + 20))
                                       .astype(np.float32), (0, 0), 28))
    A = A * 0.82 * min(1.0, float(tpl.get("text_panel", 0)))
    rgba = np.zeros((1920, 1080, 4), np.float32)
    rgba[..., :3] = col
    rgba[..., 3] = A * 255
    path = work / f"s{idx}_panel.png"
    Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA").save(path)
    t_in = min([s.get("in", 0) for _, _, _, s in pngs if "_text" in s] or [0])
    slot = {"type": "image", "wash": True, "x": 540, "y": 960, "in": max(0, t_in - 6), "dur": 20, "reveal": "blur",
            "src": str(path)}
    pngs = [(path, 1080, 1920, slot)] + list(pngs)
    pngs, dy, qa = quality_pass(tpl, tdir, scene, start, dur, pngs, dy, fonts, mw, style_of, work, idx)
    if qa:
        qa["issues"] = list(qa.get("issues") or []) + ["soft panel behind the words"]
    return pngs, dy, qa


_TRACKS = {}


def _scene_track(scene, tpl, tdir, start, dur):
    """The card's perspective in every frame of this scene, or None. A scene with "track": true follows the face of
    a card that moves through its background (the camera travels around it): the words are laid out where the card
    stands in the scene's first frame, then bent with it, frame by frame. The background's folder holds track.json
    (see tools/track_card.py)."""
    if not scene.get("track"):
        return None
    bg = tdir / (scene.get("background_override") or tpl["background"])
    tj = bg.parent / "track.json"
    if not tj.exists():
        log("no track.json next to", bg.name, ": the words stay flat")
        return None
    key = str(tj)
    if key not in _TRACKS:
        _TRACKS[key] = [np.array(h, np.float64).reshape(3, 3) for h in json.loads(tj.read_text())["H"]]
    hs = _TRACKS[key]
    fps = float(Fraction(tpl["fps"]))
    k0 = int(round(float(start) * fps))
    ref = min(max(int(scene.get("track_ref", k0)), 0), len(hs) - 1)
    back = np.linalg.inv(hs[ref])
    return [hs[min(k0 + j, len(hs) - 1)] @ back for j in range(int(round(float(dur) * fps)) + 2)]


def _tracked_scene(cmd, fc, n, ms, tpl, tdir, scene, start, dur, out):
    """Composite the words on their own transparent layer, bend that layer with the card (premultiplied, so the
    edges stay clean), and lay it over the background."""
    W, H = tpl.get("width", 1080), tpl.get("height", 1920)
    fps = tpl["fps"]
    fc = list(fc)
    fc[0] = f"color=c=black@0.0:s={W}x{H}:r={fps}:d={float(dur):.3f},format=rgba[b0]"
    fc = [f.replace("overlay=", "overlay=format=auto:", 1) if "overlay=" in f else f for f in fc]
    layer = cmd + ["-filter_complex", ";".join(fc), "-map", f"[b{n}]", "-an", "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
    bg = tdir / (scene.get("background_override") or tpl["background"])
    comp = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(start):.6f}", "-t", f"{float(dur):.6f}", "-i", str(bg),
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", fps, "-i", "-",
            "-filter_complex",
            f"[0:v]fps={fps},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={float(dur):.3f},"
            f"trim=duration={float(dur):.3f},format=yuv420p[b];"
            f"[1:v]format=gbrap,unpremultiply=inplace=1[t];[b][t]overlay=format=auto,format=yuv420p[v]",
            "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out)]
    size = W * H * 4
    p1 = subprocess.Popen(layer, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p2 = subprocess.Popen(comp, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    j = 0
    try:
        while True:
            buf = p1.stdout.read(size)
            if len(buf) < size:
                break
            im = np.frombuffer(buf, np.uint8).reshape(H, W, 4)
            a = im[:, :, 3:4]
            pre = np.empty_like(im)
            pre[:, :, :3] = (im[:, :, :3].astype(np.uint16) * a // 255).astype(np.uint8)
            pre[:, :, 3:4] = a
            m = ms[min(j, len(ms) - 1)]
            w = cv2.warpPerspective(pre, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            p2.stdin.write(w.tobytes())
            j += 1
        p2.stdin.close()
    except BrokenPipeError:
        pass
    e1 = p1.stderr.read().decode(errors="replace")
    r1, r2 = p1.wait(), p2.wait()
    e2 = p2.stderr.read().decode(errors="replace")
    if r1 != 0 or r2 != 0 or j == 0:
        raise RuntimeError("ffmpeg failed (tracked words):\n" + (e1 + e2)[-3000:])


def render_scene(tpl, tdir, scene, fields, work, idx, name=None):
    fps = Fraction(tpl["fps"])
    nframes = scene["end_frame"] - scene["start_frame"]
    # "bg_from": take this scene's background from another stretch of the video (added scenes reuse calm parts)
    start = scene.get("bg_from", scene["start_frame"]) / fps
    dur = nframes / fps
    # the words stay until the card changes (the change itself fades them); they used to fade half a second early
    fo = min(tpl.get("text_fade_out_frames", 14), 6) / fps
    fonts = font_set(name or tpl.get("name") or tdir.name, tpl)
    fmt = defaultdict(str, fields)
    if not str(fmt.get("monogram") or "").strip():  # the couple's initials for a monogram: "AS"
        fmt["monogram"] = _initials(fields, tpl.get("category", "marriage")).replace(" & ", "")
    scene = _add_parents_lines(scene, fmt)
    scene = _split_long_date(scene, fmt)
    scene = _close_empty(scene, fmt)
    scene = _divider_under_label(scene, fmt)
    scene = _venue_heading(scene)
    scene = _brisk_timing(scene)
    if any(x.get("type") in (None, "text") and "{" in str(x.get("text", "")) for x in scene["slots"]):
        # every card with words is on screen for the same time: its words come in, then stay CARD_SECONDS
        # (a card that waits for its picture, such as doors opening, adds that wait)
        first_in = min(x.get("in", 0) for x in scene["slots"] if x.get("type") in (None, "text", "divider", "art"))
        dur = Fraction(round((first_in / float(fps) + CARD_SECONDS) * float(fps))) / fps

    # the "look": text colours, position and width; a scene (e.g. one event's background) can override it
    look = {k: tpl.get(k) for k in ("ink_colors", "ink_color", "max_text_width", "text_dy")}
    look.update(scene.get("look") or {})
    dy = (look.get("text_dy") or 0) + tpl.get("_text_nudge", 0)

    def style_of(s):  # a slot's colour: its own, the look's colour for that font, its ink colour, else gold
        if s.get("gold"):  # drawn in the gold bevel whatever the ink, e.g. a monogram in gold rings
            return None
        c = s.get("color") or (look.get("ink_colors") or {}).get(s.get("font", "art")) or look.get("ink_color")
        return tuple(c) if c else None

    cap = look.get("max_text_width")  # designs with a narrow frame keep text inside it

    def mw(s):
        m = s.get("max_width")
        return min(m, cap) if (m and cap) else (m or cap)

    def layout(scene, dy):
        pngs = []
        clips = [s for s in scene["slots"] if s.get("type") == "clip"]  # moving pictures, e.g. the couple walking
        date_layout = (scene.get("look") or {}).get("date_layout", tpl.get("date_layout"))
        split_date = date_layout == "split"
        pipe_date = date_layout == "pipe"  # one line: "16 APRIL 2026  |  7:00 PM", leaving more room for the picture
        for k, s in enumerate(scene["slots"]):
            p = work / f"s{idx}_{k}.png"
            if s.get("type") == "clip":
                continue
            if pipe_date and s.get("text") == "{time}":
                continue  # on the date's own line
            if pipe_date and s.get("text") == "{date}" and fmt["date"].strip():
                s = {**s, "text": "{date}  |  {time}" if fmt["time"].strip() else "{date}",
                     "size": int(s["size"] * 0.82), "_grow": -105}
            if s.get("type") == "divider":
                w, h = divider_png(s.get("width", 300), p, style_of(s), s.get("style") or look.get("divider") or tpl.get("divider"))
            elif s.get("type") == "image":  # full-colour picture, e.g. the couple illustration
                if not (ROOT / "art" / s["src"]).exists():
                    continue  # a picture not added yet (e.g. the sehra for the groom's card)
                im = Image.open(ROOT / "art" / s["src"]).convert("RGBA")
                sc = s["size"] / im.height
                im = im.resize((max(1, int(im.width * sc)), s["size"]), Image.LANCZOS)
                im.save(p)
                w, h = im.size
            elif s.get("type") == "art":
                if s.get("if") and not fmt[s["if"]].strip():
                    continue
                w, h = art_png(ROOT / "art" / s["src"], s["size"], mw(s), style_of(s), p)
            elif split_date and s.get("text") == "{time}":
                continue  # drawn inside the date block
            elif split_date and s.get("text") == "{date}" and _date_parts(fmt["date"]):
                h0 = int(s["size"] * 1.4)
                w, h = date_block_png(_date_parts(fmt["date"]), fmt["time"].strip(), fonts, s["size"], mw(s) or 860, p,
                                      look)
                s = {**s, "_grow": h - h0}
            else:
                if "{couple_title}" in s.get("text", ""):
                    continue  # the couple card has no heading (older orders may still carry one)
                text = s["text"].format_map(fmt).strip()
                if not text:
                    continue
                if s.get("case") == "title":  # the small lines read quieter in title case than in capitals
                    text = _title_case(text)
                if s.get("lines", 1) > 1:  # a blessing: balanced lines, as many as it needs up to "lines"
                    text = _balanced_lines(text, s["lines"], s.get("chars_per_line", 30))
                fp, kf = slot_font(fonts, s)
                size = int(s["size"] * FONT_SCALE.get(fp.name, 1.0) * kf)
                if s.get("_min_px") and FONT_SCALE.get(fp.name, 1.0) * kf < 1.0 and not scene.get("_relax_min"):
                    size = max(size, int(s["_min_px"]))
                if "{title}" in s["text"] and not scene.get("_relax_min") and not scene.get("_no_grow"):
                    # the function's name leads the card: its capitals at least a fifth taller than the hall's
                    ven = next((v for v in scene["slots"] if "{venue}" in str(v.get("text", "")) and v.get("size")), None)
                    if ven:
                        vfp, vkf = slot_font(fonts, ven)
                        vsize = int(ven["size"] * FONT_SCALE.get(vfp.name, 1.0) * vkf)
                        vsize = _min_readable(vfp, vsize, ven.get("font"), 1.35)
                        if any(k in ven["text"] for k in EMPHASIS):  # the hall is drawn bigger still
                            vsize = int(vsize * EMPHASIS_SCALE[ven.get("font") == "caps"])

                        def cap(fpath, z):
                            bb = _font(fpath, z).getbbox("H")
                            return bb[3] - bb[1]
                        need = 1.2 * cap(vfp, vsize)
                        top = int(size * 1.6)
                        while size < top and cap(fp, size) < need:
                            size += 4
                key_line = any(k in s["text"] for k in ("{invite_hosts}", "{venue}", "{date}"))
                lead = any(k in s["text"] for k in ("_name}", "_short}", "{title}", "{invite_hosts}", "{venue}"))
                if not scene.get("_relax_min") and not s.get("_keep_size") and (lead or not scene.get("_relax_details")):  # (a card or line that cannot fit them at phone size keeps its own sizes)
                    size = _min_readable(fp, size, s.get("font"), 1.35 if key_line else 1.0)
                if any(k in s["text"] for k in EMPHASIS):  # couple names and the hall: bigger and bold
                    _, h0 = text_png(text, fp, size, mw(s), p, style_of(s))
                    big = int(size * EMPHASIS_SCALE[s["font"] == "caps"])
                    # names of people stay on one line; a hall or a family list may go onto two lines
                    two = (not scene.get("fit_box") or s["font"] == "caps") and (s["font"] != "script" or len(text.split()) >= 3) or any(
                        k in s["text"] for k in ("{compliments}", "{invite_hosts}", "{groom_name}", "{bride_name}"))
                    w, h = text_png(text, fp, big, mw(s), p, style_of(s), bold=True, wrap=two)
                    s = {**s, "_grow": h - h0, "_text": text, "_big": big, "_two": two}
                else:
                    w, h = text_png(text, fp, size, mw(s), p, style_of(s))
                    two = False
                    when = any(k in s.get("text", "") for k in ("{date}", "{time}", "_date_line}", "_time_line}"))
                    title = "{title}" in s.get("text", "")  # "Valima Ceremony" may go on two lines to stay big
                    if ((s["font"] != "script" and len(text) > 16) or (title and len(text) > 10)) \
                            and len(text.split()) >= 2 and "\n" not in text and not when:
                        # a long line (a parent's full name, "the Most Beneficent...") goes on two lines
                        # rather than being shrunk too small to read
                        w2, h2 = text_png(text, fp, size, mw(s), p, style_of(s), wrap=True)
                        if h2 > h * 1.4:  # it did wrap
                            two, h0, w, h = True, h, w2, h2
                    s = {**s, "_text": text, "_size": size, "_two": two, **({"_grow": h - h0} if two else {})}
            pngs.append((p, w, h, s))
        pngs = _reflow(pngs)
        pngs = _snug_divider(pngs, scene.get("id"))
        if scene.get("auto_place", tpl.get("auto_place", True)):
            bg_path = tdir / (scene.get("background_override") or tpl["background"])
            dy = _place_in_calm(bg_path, float(start), pngs, dy, work, idx, fonts, mw, style_of,
                                hold=bool(tpl.get("_text_nudge")))
        return pngs, dy

    # bigger lines (see _readable) must not crowd a card: if the words run into each other, onto a picture or
    # off the screen, the card steps back halfway to its original sizes, then all the way
    dy0 = dy
    tries = []
    for blend in (1.0, 0.5, 0.0) if any("_s0" in x for x in scene["slots"]) else (1.0,):
        sc_try = scene if blend == 1.0 else _blend_sizes(scene, blend)
        _place_in_calm.last_worst = 0.0
        pngs, dy = layout(sc_try, dy0)
        bad = _crowded(pngs, dy, sc_try.get("slots"))
        on_picture = _place_in_calm.last_worst if scene.get("auto_place", tpl.get("auto_place", True)) else 0.0
        on_picture = 0.0 if on_picture != on_picture else float(on_picture)  # nothing measured (NaN)
        tries.append((bad, on_picture, blend, sc_try, pngs, dy))
        if not bad and on_picture <= 0.6:
            break
    if all(t[0] for t in tries) and any("_venue_s0" in x for x in scene["slots"]):
        scene = _undo_venue(scene)  # first the hall's name goes back to its own size
        for blend in (1.0, 0.5, 0.0) if any("_s0" in x for x in scene["slots"]) else (1.0,):
            sc_try = scene if blend == 1.0 else _blend_sizes(scene, blend)
            _place_in_calm.last_worst = 0.0
            pngs, dy = layout(sc_try, dy0)
            bad = _crowded(pngs, dy, sc_try.get("slots"))
            on_picture = _place_in_calm.last_worst if scene.get("auto_place", tpl.get("auto_place", True)) else 0.0
            on_picture = 0.0 if on_picture != on_picture else float(on_picture)
            tries.append((bad, on_picture, blend, sc_try, pngs, dy))
            if not bad and on_picture <= 0.6:
                break
    if all(t[0] for t in tries):
        # the phone-size lines run into each other or onto the card's picture at every size: this card keeps
        # its design's own sizes instead (they were made to fit it)
        for blend in (1.0, 0.5, 0.0) if any("_s0" in x for x in scene["slots"]) else (1.0,):
            sc_try = {**(scene if blend == 1.0 else _blend_sizes(scene, blend)), "_relax_min": True}
            _place_in_calm.last_worst = 0.0
            pngs, dy = layout(sc_try, dy0)
            bad = _crowded(pngs, dy, sc_try.get("slots"))
            on_picture = _place_in_calm.last_worst if scene.get("auto_place", tpl.get("auto_place", True)) else 0.0
            on_picture = 0.0 if on_picture != on_picture else float(on_picture)
            tries.append((bad, on_picture, blend, sc_try, pngs, dy))
            if not bad and on_picture <= 0.6:
                break
    # the biggest size that keeps the lines apart and off the picture as well as smaller sizes would; a busy
    # background (a lattice, an arch) that no size avoids is no reason to make the words smaller
    clear = [t for t in tries if not t[0]]
    if clear:
        best = min(t[1] for t in clear)
        ok = [t for t in clear if t[1] <= max(0.6, best + 0.12)] or clear
        bad, _, _, sc_try, pngs, dy = max(ok, key=lambda t: t[2])
    else:
        bad, _, _, sc_try, pngs, dy = tries[-1]
        pngs = _unstack(pngs, dy)  # still touching at the design's own sizes: open the gaps a little
    sc_base, dy_base = sc_try, dy
    if (OPEN_SPACE and not sc_base.get("fit_box") and sc_base.get("auto_place", tpl.get("auto_place", True))
            and any(x.get("type") in (None, "text") and "{" in str(x.get("text", "")) for x in sc_base["slots"])):
        band = _known_open_space(tpl, tdir, scene, start, dur, pngs, work, idx, name or tdir.name)
        words = [(s["y"] + dy - h / 2, s["y"] + dy + h / 2) for p, w, h, s in pngs
                 if "_text" in s and not s.get("wash")]
        if band and words:
            bt, bb = min(a for a, _ in words), max(b for _, b in words)
            shared = min(bb, band[1]) - max(bt, band[0])
            # the words move into the measured space when it is clearly roomier than what the design gave them
            # and covers most of where the design put them (so a card never jumps to an unrelated corner)
            if band[1] - band[0] >= 1.15 * (bb - bt) and shared >= 0.5 * (bb - bt):
                bw = band[2] if len(band) > 2 else 980
                sc_base = {**sc_base, "fit_box": band[:2], "auto_place": False, "_auto_box": True,
                           "slots": [{**x, "max_width": min(x.get("max_width") or 9999, bw - 30)}
                                     if x.get("type") in (None, "text") else x for x in sc_base["slots"]]}
                sc_try = sc_base
                pngs, dy = layout(sc_try, dy0)

    def fit(sc_try, pngs, dy):
        box = sc_try.get("fit_box")  # [top, bottom]: the space the words must stay in (e.g. a plaque); fit them to it
        if box:
            # a measured open band, or a design whose whole card is its frame ("fit_all"): every word goes in it
            every = sc_try.get("_auto_box") or sc_try.get("fit_all")

            def inside(s):  # only the lines placed in the space (a verse or rule above it stays where it is)
                return s.get("type") not in ("image", "clip") and not s.get("wash") and (
                    every or s.get("_y_set", s["y"]) >= box[0] - 60)

            def extent(ps, d):
                ys = []
                for p, w, h, s in ps:
                    if inside(s):
                        ink = _ink_box(p) if "_text" in s else None
                        ys.append((s["y"] + d - h / 2 + ink[1], s["y"] + d - h / 2 + ink[3]) if ink else
                                  (s["y"] + d - h / 2 + 8, s["y"] + d + h / 2 - 8))
                return (min(a for a, _ in ys), max(b for _, b in ys)) if ys else (box[0], box[1])
            pngs = _unstack(pngs, dy, gap=24)
            top, bot = extent(pngs, dy)
            k = 1.0
            def smallest(sc):  # the smallest letter size among the words in the space
                return min([x["size"] for x in sc["slots"] if x.get("size") and x.get("type") in (None, "text")
                            and x.get("y", 0) >= box[0] - 60] or [99])
            # too tall: first close up the space between the lines, then make the letters a little smaller,
            # step by step; never below what a phone shows clearly
            def ok(x):  # the words and their divider move together, so the order never changes
                return x.get("type") in (None, "text", "art", "divider") and (every or x.get("y", 0) >= box[0] - 60)
            first = {i: x.get("size", 0) for i, x in enumerate(sc_try["slots"])}
            # names and titles keep most of their size; a card that cannot fit at phone size lets them go smaller
            name_keep = 0.55 if sc_try.get("_relax_min") else 0.8

            def floor(x):  # titles and names may become much smaller; the details keep most of their size
                i = next((i for i, y in enumerate(sc_try["slots"]) if y is x), None)
                s0 = first.get(i, x.get("size", 0)) if i is not None else x.get("size", 0)
                t = x.get("text", "")
                big = x.get("font") == "script" or "{title}" in t or "_short}" in t or "{couple_joiner}" in t
                if "{venue}" in t:  # the hall's name stays a heading: above the date and address lines
                    return min(s0, max(42, int(s0 * name_keep),
                                       0 if sc_try.get("_relax_min") else int(1.3 * detail_top)))
                if "{title}" in t:  # the function's name always leads: well above every detail line and the hall
                    ven = max([y.get("size", 0) for y in sc_try["slots"] if "{venue}" in str(y.get("text", ""))] or [0])
                    return min(s0, max(42, int(s0 * (0.55 if sc_try.get("_relax_min") else 0.72)), int(1.5 * detail_top), int(1.1 * ven)))
                if "_name}" in t or "_short}" in t:  # the bride's and groom's names lead their cards too
                    # (a script's small letters look much smaller than capitals of the same size)
                    return min(s0, max(42, int(s0 * name_keep), int((1.6 if x.get("font") == "script" else 1.3) * detail_top)))
                # dates and addresses stay readable: a card sized for a phone keeps 92%; one the general rule made
                # bigger (_readable, about +30%) may come back to about its own size
                keep = 0.92 if sc_try.get("sized_for_phone") else 0.65
                return min(s0, max(42, int(s0 * (0.55 if big else keep))))
            detail_top = max([int(x.get("size", 0) * (0.92 if sc_try.get("sized_for_phone") else 0.65)) for x in sc_try["slots"] if ok(x) and x.get("type") in (None, "text")
                              and not any(k in x.get("text", "") for k in ("{title}", "_short}", "{couple_joiner}", "{venue}"))
                              and x.get("font") != "script"] or [0])
            ys0 = [x["y"] for x in sc_try["slots"] if ok(x)]
            y_top = min(ys0) if ys0 else box[0]
            steps = 0
            while bot - top > box[1] - box[0] and steps < 14:
                steps += 1
                gap_k = 0.9 if steps <= 6 else 1.0           # spacing first (down to about half)
                size_k = 0.92 if steps > 2 else 1.0          # letters after the first two steps
                if gap_k == 1.0 and not any(x.get("size", 0) > floor(x) + 2 for x in sc_try["slots"] if ok(x)):
                    break  # every line is already as small as a phone can show clearly
                sc_try = {**sc_try, "slots": [{**x, "y": int(y_top + (x["y"] - y_top) * gap_k),
                                               **({"size": max(int(x["size"] * size_k), floor(x))}
                                                  if x.get("size") else {}),
                                               **({"_min_px": int(x["_min_px"] * size_k)} if x.get("_min_px") else {})}
                                              if ok(x) else x
                                              for x in sc_try["slots"]]}
                pngs, dy = layout(sc_try, dy0)
                pngs = _unstack(pngs, dy, gap=24)
                top, bot = extent(pngs, dy)
            H = box[1] - box[0]
            if (steps == 0 and bot - top < 0.8 * H and not sc_try.get("_relax_min") and not sc_try.get("_relax_lines")
                    and not sc_try.get("_no_grow")
                    and tpl.get("grow", True) and sc_try.get("grow", True)):
                # room to spare: the words grow to fill about 80% of the space, up to 1.45 times their size,
                # gaps and letters together (a line never grows wider than its own width allows)
                k = min(1.45, 0.8 * H / max(1.0, bot - top))
                while k >= 1.05:
                    cand = {**sc_try, "slots": [{**x, "y": int(y_top + (x["y"] - y_top) * k),
                                                 **({"size": int(x["size"] * k)} if x.get("size") else {})}
                                                if ok(x) else x for x in sc_try["slots"]]}
                    p2, d2 = layout(cand, dy0)
                    p2 = _unstack(p2, d2, gap=24)
                    t2, b2 = extent(p2, d2)
                    if b2 - t2 <= 0.85 * H and not _crowded(p2, d2, cand.get("slots")):
                        sc_try, pngs, dy, top, bot = cand, p2, d2, t2, b2
                        break
                    k -= 0.1
            if bot - top > box[1] - box[0]:
                # still too much to fit at a readable size: start at the top of the space and run on below it;
                # the quality pass puts a soft panel behind any line that lands on the busy part of the picture
                box = [box[0], min(SAFE[3] - 20, box[0] + (bot - top))]
                sc_try = {**sc_try, "fit_box": box, "_fit_overflow": True}
            shift = (box[0] + box[1]) / 2 - (top + bot) / 2  # centred in the space
            pngs = [(p, w, h, {**s, "y": s["y"] + shift}) if inside(s) else (p, w, h, s) for p, w, h, s in pngs]
        return sc_try, pngs, dy

    # fit, check and correct; when the check had to narrow lines on a fitted card (a line reaching the
    # flowers), the card is fitted again with those narrower lines and checked again: correct, then verify
    for attempt in (1, 2, 3, 4, 5, 6, 7, 8, 9):
        sc_try, pngs, dy = fit(sc_try, pngs, dy)
        scene = sc_try
        clips = [s for s in scene["slots"] if s.get("type") == "clip"]  # moving pictures, e.g. the couple walking

        # the quality pass: checks this card as it will look and corrects what it can (see quality_pass)
        try:
            pngs, dy, qa = quality_pass(tpl, tdir, scene, start, dur, pngs, dy, fonts, mw, style_of, work, idx)
        except Exception as e:
            log("quality check skipped:", e)
            qa = None
        narrow = (qa or {}).get("narrow") or {}
        crit = (qa or {}).get("critical") or []
        if attempt == 1 and sc_base.get("fit_box") and narrow and crit:
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        if attempt == 1 and not sc_base.get("fit_box") and any("decoration" in c or "overlap" in c for c in crit):
            # words the design placed on flowers or on the couple: find where this picture leaves open
            # space and fit the words there, then check again (the plan: never fixed positions blindly)
            try:
                band = _open_band(tdir / (scene.get("background_override") or tpl["background"]), start, dur,
                                  pngs, work, idx, clip_slots=sc_base.get("slots"))
            except Exception as e:
                log("could not measure the open space:", e)
                band = None
            if band:
                # (lines are not squeezed to the band's width: wrapping them makes the block taller and pushes it
                # onto the people; the edge narrowing and the soft panel look after line ends instead)
                sc_base = {**sc_base, "fit_box": band[:2], "auto_place": False, "_auto_box": True}
                sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                               if x.get("text") in narrow else x for x in sc_base["slots"]]}
                pngs, dy = layout(sc_try, dy0)
                continue
        feet = [x for x in sc_base["slots"] if x.get("type") in ("image", "clip") and not x.get("wash")
                and x.get("size") and x.get("y", 0) + x["size"] / 2 >= 1850]  # people standing at the foot
        if attempt in (2, 3) and sc_base.get("_auto_box") and feet and any(
                "decoration" in c or "overlap" in c or "frame" in c for c in crit):
            # still no room for the words above the people standing at the foot of the card: draw them a
            # little smaller, feet still on the ground, and measure the open space again
            slots = [{**x, "size": int(x["size"] * 0.85), "y": int(x["y"] + x["size"] * 0.075)} if x in feet else x
                     for x in sc_base["slots"]]
            sc_base = {**sc_base, "slots": slots}
            pngs, dy = layout({**sc_base, "fit_box": None}, dy0)
            try:
                band = _open_band(tdir / (scene.get("background_override") or tpl["background"]), start, dur,
                                  pngs, work, idx, clip_slots=sc_base.get("slots"))
            except Exception:
                band = None
            if band:
                sc_base = {**sc_base, "fit_box": band[:2]}
                sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                               if x.get("text") in narrow else x for x in sc_base["slots"]]}
                pngs, dy = layout(sc_try, dy0)
                continue
        if crit and not sc_base.get("_no_grow") and attempt < 8:
            # a problem after the words grew to fill the space: first they keep their own sizes
            sc_base = {**sc_base, "_no_grow": True}
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        if crit and any("_venue_s0" in x for x in sc_base["slots"]) and attempt < 9:
            # a problem on a card whose hall name was made bigger: first the hall's name goes back to its size
            sc_base = _undo_venue(sc_base)
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        named = [m.group(1).strip().lower() for c in crit if ("decoration" in c or "outside" in c)
                 for m in [re.search(r"'(.+)'", c)] if m]
        if named and not sc_base.get("_relax_lines") and not sc_base.get("_relax_min") and attempt < 5:
            # first only the lines that reach the decoration go back to their design size; the rest stay big
            def hit(x):
                t = str(x.get("text", "")).format_map(fmt).strip().lower()
                return bool(t) and any(t.startswith(n) or n.startswith(t[:18]) for n in named)
            sc_base = _undo_venue(sc_base)
            sc_base = {**sc_base, "_relax_lines": True,
                       "slots": [{**x, "_keep_size": True} if x.get("text") and hit(x) else x for x in sc_base["slots"]]}
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        if crit and not sc_base.get("_relax_details") and not sc_base.get("_relax_min") and attempt < 6:
            # then the hall's name and the detail lines go back to their design sizes; names and title stay big
            sc_base = {**_undo_venue(sc_base), "_relax_details": True}
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        if crit and not sc_base.get("_relax_min") and attempt < 7:
            sc_base = _undo_venue(sc_base)
            # the phone-size floor pushed the words onto the decoration: this card keeps its design's own sizes
            sc_base = {**sc_base, "_relax_min": True}
            sc_try = {**sc_base, "slots": [{**x, "max_width": min(x.get("max_width") or 9999, narrow[x["text"]])}
                                           if x.get("text") in narrow else x for x in sc_base["slots"]]}
            pngs, dy = layout(sc_try, dy0)
            continue
        break
    if float(tpl.get("text_panel", 0)) > 0 and any("decoration" in c for c in ((qa or {}).get("critical") or [])):
        # (a design can turn the panel down or off with "text_panel": 0..1 in its template.json)
        # last resort, after every fitting step: the words cannot avoid the decoration at a readable size, so a
        # soft feathered panel in the card's own paper tone goes behind the block (the plan's "subtle translucent
        # text panel"), and the card is checked again with the panel counted
        try:
            pngs, dy, qa = _add_text_panel(pngs, dy, scene, style_of, work, idx, tpl, tdir, start, dur, fonts, mw)
        except Exception as e:
            log("could not add the text panel:", e)
    render_scene.last_qa = qa

    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{float(start):.6f}", "-t", f"{float(dur):.6f}",
           "-i", str(tdir / (scene.get("background_override") or tpl["background"]))]
    reveal = scene.get("reveal") or tpl.get("text_reveal", "rise")

    def eff(s):  # the reveal a slot really gets ("letters" only works on lines of text)
        r = s.get("reveal") or reveal
        if r in ("letters", "grow") and (s.get("type") not in (None, "text") or "_text" not in s):
            return "blur"
        if r == "ink" and s.get("type") != "image":
            return "blur"
        return r

    for p, w, h, s in pngs:
        if eff(s) in ("letters", "ink", "grow"):
            maker = {"letters": letters_clip, "ink": ink_clip, "grow": grow_clip}[eff(s)]
            clip_path, _ = maker(p, p.with_suffix(".webm"), tpl["fps"], seed=hash(p.name) % 1000)
            cmd += ["-c:v", "libvpx-vp9", "-i", str(clip_path)]
            continue
        cmd += ["-loop", "1", "-framerate", tpl["fps"], "-t", f"{float(dur):.6f}", "-i", str(p)]
        if eff(s) in ("blur", "swoosh") and not s.get("pop") and s.get("walk_from_x") is None:
            bp = p.with_name(p.stem + "_blur.png")  # a soft copy that dissolves into the sharp one
            _soft_copy(p, bp, 9)
            cmd += ["-loop", "1", "-framerate", tpl["fps"], "-t", f"{float(dur):.6f}", "-i", str(bp)]
    for s in clips:  # VP9 with transparency needs its own decoder named
        cmd += ["-c:v", "libvpx-vp9", "-i", str(ROOT / "art" / s["src"])]
    # a background shorter than the card holds its last picture to the end
    fc = [f"[0:v]fps={tpl['fps']},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={float(dur):.3f},"
          f"trim=duration={float(dur):.3f},format=yuv420p[b0]"]
    n, i = 0, 1
    for p, w, h, s in pngs:
        tin = float(s["in"] / fps)
        d = max(float(s.get("dur", 22) / fps), 0.1)
        tout = float(dur - fo)
        x = int(round(s["x"] - w / 2))
        y = int(round(s["y"] + (0 if s.get("type") == "image" else dy) - h / 2))
        if eff(s) in ("letters", "ink", "grow"):
            yc = int(round(s["y"] + (0 if s.get("type") == "image" else dy)))
            fc.append(f"[{i}:v]fps={tpl['fps']},format=rgba,setpts=PTS-STARTPTS,"
                      f"tpad=start_duration={tin:.3f}:start_mode=add:color=black@0:stop_mode=clone:"
                      f"stop_duration={float(dur):.3f},trim=duration={float(dur):.3f},"
                      f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1[t{i}]")
            fc.append(f"[b{n}][t{i}]overlay=x='{int(s['x'])}-w/2':y='{yc}-h/2'[b{n + 1}]")
            n += 1
            i += 1
            continue
        if s.get("pop"):  # flowers that pop up: grow from a corner with a little bounce
            ax, ay = s["pop"]
            d3 = float(s.get("pop_frames", 24) / fps)
            u = f"min(1,max(0,(t-{tin:.3f})/{d3:.3f}))"
            sc = f"max(0.02,(1-pow(1-{u},3))+0.07*sin(PI*{u}))"
            W0, H0 = int(w) // 2 * 2, int(h) // 2 * 2
            # the picture shrinks inside a frame of fixed size (newer ffmpeg refuses frames that change size)
            fc.append(f"[{i}:v]format=rgba,scale={W0}:{H0},fade=t=in:st={tin:.3f}:d=0.25:alpha=1,"
                      f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1,"
                      f"scale=w='max(2,trunc({W0}*min(1,{sc})/2)*2)':h='max(2,trunc({H0}*min(1,{sc})/2)*2)':eval=frame,"
                      f"pad=w={W0}:h={H0}:x='(ow-iw)*{ax}':y='(oh-ih)*{ay}':color=black@0:eval=frame,"
                      f"format=rgba[t{i}]")
            fc.append(f"[b{n}][t{i}]overlay=x={int(s['x'] - W0 / 2)}:y={int(s['y'] - H0 / 2)}[b{n + 1}]")
            n += 1
            i += 1
            continue
        if s.get("walk_from_x") is not None:
            x0 = int(round(s["walk_from_x"] - w / 2))
            wd = float(s.get("walk_frames", 150) / fps)
            u = f"min(1,max(0,(t-{tin:.3f})/{wd:.3f}))"
            ease = f"(1-pow(1-{u},2))"  # slows down as they arrive
            fc.append(f"[{i}:v]format=rgba,fade=t=in:st={tin:.3f}:d=0.6:alpha=1,"
                      f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1[t{i}]")
            fc.append(f"[b{n}][t{i}]overlay=x='{x0}+({x}-{x0})*{ease}':"
                      f"y='{y}-7*abs(sin(t*5.5))*(1-{u})':eval=frame[b{n + 1}]")
            n += 1
            i += 1
            continue
        if eff(s) in ("blur", "swoosh"):
            d2 = d * 1.4
            xs = str(x)
            if eff(s) == "swoosh":  # glides in from the left and slows down as it lands
                u = f"min(1,max(0,(t-{tin:.3f})/{d2:.3f}))"
                side = -1 if (i // 2) % 2 == 0 else 1  # lines alternate: from the left, from the right
                xs = f"'{x}+({side * 40})*pow(1-{u},3)'"  # a short glide: a long one reads as drifting
            ev = ":eval=frame" if xs != str(x) else ""
            fc.append(f"[{i + 1}:v]format=rgba,fade=t=in:st={tin:.3f}:d={d2 * 0.45:.3f}:alpha=1,"
                      f"fade=t=out:st={tin + d2 * 0.45:.3f}:d={d2 * 0.55:.3f}:alpha=1[u{i}]")
            fc.append(f"[b{n}][u{i}]overlay=x={xs}:y={y}{ev}[b{n + 1}]")
            n += 1
            fc.append(f"[{i}:v]format=rgba,fade=t=in:st={tin + d2 * 0.25:.3f}:d={d2 * 0.75:.3f}:alpha=1,"
                      f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1[t{i}]")
            fc.append(f"[b{n}][t{i}]overlay=x={xs}:y={y}{ev}[b{n + 1}]")
            n += 1
            i += 2
        else:
            fc.append(f"[{i}:v]format=rgba,fade=t=in:st={tin:.3f}:d={d:.3f}:alpha=1,"
                      f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1[t{i}]")
            fc.append(f"[b{n}][t{i}]overlay=x={x}:y='{y}+14*max(0,1-(t-{tin:.3f})/{d:.3f})':eval=frame[b{n + 1}]")
            n += 1
            i += 1
    for s in clips:  # plays once from its "in" frame, then holds its last picture
        tin = float(s["in"] / fps)
        tout = float(dur - fo)
        h = int(s["size"]) // 2 * 2
        fc.append(f"[{i}:v]fps={tpl['fps']},scale=-2:{h},format=rgba,setpts=PTS-STARTPTS,"
                  f"tpad=start_duration={tin:.3f}:start_mode=add:color=black@0:stop_mode=clone:stop_duration={float(dur):.3f},"
                  f"trim=duration={float(dur):.3f},fade=t=in:st={tin:.3f}:d=0.8:alpha=1,"
                  f"fade=t=out:st={tout:.3f}:d={float(fo):.3f}:alpha=1[c{i}]")
        fc.append(f"[b{n}][c{i}]overlay=x='{s['x']}-w/2':y='{s['y']}-h/2'[b{n + 1}]")
        n += 1
        i += 1
    out = work / f"scene_{idx:02d}.mp4"
    ms = _scene_track(scene, tpl, tdir, start, dur)
    if ms is not None:  # a card that moves: the words move with it
        _tracked_scene(cmd, fc, n, ms, tpl, tdir, scene, start, dur, out)
        return out, float(dur)
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[b{n}]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out)]
    run(cmd)
    return out, float(dur)


def event_scene(scene, title):
    """For designs with "event_backgrounds", each event card uses the background matching its name
    (e.g. "Haldi Ceremony" -> the Haldi background). Keys are regular expressions."""
    for pattern, bg in (scene.get("event_backgrounds") or {}).items():
        if re.search(pattern, title or "", re.I):
            if isinstance(bg, dict):  # {"background": ..., "look": {...}, "slots": [...], "bg_from": n}
                out = {**scene, "background_override": bg["background"], "look": bg.get("look")}
                if bg.get("no_pop"):  # a page with its own painted flowers: no popping flowers on top
                    out["slots"] = [x for x in scene["slots"] if not x.get("pop")]
                    for k in ("fit_box", "fit_all", "auto_place"):  # nor the rose page's place for the words
                        out.pop(k, None)
                if bg.get("slots"):  # a colour wash goes under the words, people and flowers on top
                    out["slots"] = ([x for x in bg["slots"] if x.get("wash")] + out.get("slots", scene["slots"]) +
                                    [x for x in bg["slots"] if not x.get("wash")])
                if "bg_from" in bg:
                    out["bg_from"] = bg["bg_from"]
                if bg.get("fit_box"):  # the plain part of this function's picture, where its words must stay
                    out["fit_box"] = bg["fit_box"]
                return out
            return {**scene, "background_override": bg}
    return scene


NOT_A_NAME = re.compile(r"^\s*(daughter|son|d\s*/\s*o|s\s*/\s*o|w\s*/\s*o|beloved|grand\s*daughter|grand\s*son)\b", re.I)
LABEL_KEYS = ("_label", "_relation", "couple_joiner", "couple_title", "couple_line", "save_line1", "save_title",
              "dua_title", "groom_nickname", "bismillah")


def tidy_fields(fields):
    """Fixes what a card often leaves out: a name that is really a relation ("Daughter of") is no name, and a
    couple card with only one name drops its "with"."""
    f = dict(fields)
    for who in ("bride", "groom"):
        father = str(f.get(f"{who}_father") or "").strip()
        if NOT_A_NAME.match(str(f.get(f"{who}_name") or "")):
            f[f"{who}_name"] = ""
        short = str(f.get(f"{who}_short") or "").strip()
        if father and not str(f.get(f"{who}_name") or "").strip() and (not short or NOT_A_NAME.match(short)):
            # the card names the bride by her parents: "Ayaan with Daughter of", her parents under it
            f[f"{who}_short"] = "Daughter of" if who == "bride" else "Son of"
        elif NOT_A_NAME.match(short) and not father:
            f[f"{who}_short"] = ""  # "Daughter of" with no parents to name says nothing
    if not str(f.get("bride_short") or "").strip() or not str(f.get("groom_short") or "").strip():
        f["couple_joiner"] = ""
    # "Under the guardianship of", "With the blessings of" ...: the names under such a heading are elders, not
    # the hosts; ours says "INVITED BY" and names the parents
    guardians = bool(re.search(r"guardian|blessing|patronage|auspices|under the|presence of|grace of",
                               str(f.get("invite_label") or ""), re.I))
    if guardians:
        f["invite_label"] = "INVITED BY"
    f["host_side"] = host_side(f)
    # the hosts are always the sending side's parents, never grandparents or elders: with the father named, the
    # card says "MRS & MR. <father>"; when he isn't, the hosts give him (unless they were the elders' names)
    who = f["host_side"]
    hosts = "" if guardians else str(f.get("invite_hosts") or "").strip()
    father = str(f.get(f"{who}_father") or "").strip()
    if father:
        label = str(f.get(f"{who}_parents_label") or "").strip() or "MRS & MR."
        f["invite_hosts"] = f"{label} {father}"
    else:
        f["invite_hosts"] = hosts
    if hosts and not father:
        m = re.match(r"^\s*((?:MRS?\.?|MS\.?|DR\.?|ALHAJ|HAJI|JANAB)\s*(?:&|AND)\s*(?:MRS?\.?|DR\.?)\s*)(.+)$", hosts, re.I)
        if m:
            f[f"{who}_father"] = m.group(2).strip()
            if not str(f.get(f"{who}_parents_label") or "").strip():
                f[f"{who}_parents_label"] = m.group(1).strip().upper()
    if not str(f.get(f"{who}_relation") or "").strip():
        f[f"{who}_relation"] = "D/O" if who == "bride" else "S/O"
    return f


def host_side(f):
    """'bride' when the bride's family sends the card (the card says so, or 'of our daughter'), else 'groom'."""
    side = str(f.get("host_side") or "").strip().lower()
    if side in ("bride", "groom"):
        return side
    words = " ".join(str(f.get(k) or "") for k in ("invite_line1", "invite_line2")).lower()
    return "bride" if re.search(r"\bdaughter\b", words) and not re.search(r"\bson\b", words) else "groom"


def _scene_is_empty(sc, fields):
    """True when every line that carries real details (not just a label like "THE BRIDE" or "Please") is blank."""
    fmt = defaultdict(str, fields)
    content = [x["text"] for x in sc.get("slots", []) if x.get("text") and "{" in x["text"]
               and not any(k in x["text"] for k in LABEL_KEYS)]
    return bool(content) and not any(t.format_map(fmt).strip() for t in content)


def _bride_first(sc):
    """The couple card with the bride's name in the groom's place and his in hers."""
    slots = [dict(x) for x in sc.get("slots", [])]
    g = next((x for x in slots if x.get("text") == "{groom_short}"), None)
    b = next((x for x in slots if x.get("text") == "{bride_short}"), None)
    if g and b:
        g["text"], b["text"] = "{bride_short}", "{groom_short}"
    return {**sc, "slots": slots}


def second_couple_fields(job_fields):
    """The fields for the second couple of a two-couple card, or None for an ordinary card."""
    f = dict(job_fields)
    if not any(str(f.get("c2_" + k) or "").strip() for k in ("bride_name", "bride_short", "groom_name", "groom_short")):
        return None
    for k in COUPLE_KEYS:
        v = str(f.get("c2_" + k) or "").strip()
        if v:
            f[k] = v
        elif k.endswith(("_relation",)):
            pass  # "D/O", "S/O": the same wording
        else:
            f[k] = ""  # his own father, her own name: never the first couple's
    return tidy_fields(f)


def _join_names(a, b):
    a, b = str(a or "").strip(), str(b or "").strip()
    return f"{a} & {b}" if a and b else a or b


def expand_couples(scenes, job_fields):
    """[(scene, fields or None)]. A two-couple card shows each couple's names scene and each groom's parents; the
    brides' parents once when they are the same people."""
    f2 = second_couple_fields(job_fields)
    if not f2:
        return [(sc, None) for sc in scenes]
    f1 = dict(job_fields)
    same_bride_parents = (str(f1.get("bride_father") or "").strip() == str(f2.get("bride_father") or "").strip()
                          or not str(f2.get("bride_father") or "").strip())
    out = []
    for sc in scenes:
        sid = sc.get("id")
        if sid in ("couple", "groom"):
            out += [(sc, f1), (sc, f2)]
        elif sid == "bride":
            if same_bride_parents:
                both = dict(f1)
                both["bride_name"] = _join_names(f1.get("bride_name"), f2.get("bride_name"))
                both["bride_short"] = _join_names(f1.get("bride_short"), f2.get("bride_short"))
                out.append((sc, both))
            else:
                out += [(sc, f1), (sc, f2)]
        else:
            out.append((sc, None))
    return out


def build_scene_list(tpl, job_fields, events):
    """Expands repeating scenes. Returns [(scene, fields, transition_in)]."""
    items = []
    job_fields = tidy_fields(job_fields)
    scenes = list(tpl["scenes"])
    if job_fields.get("host_side") == "bride":  # the bride's family's card: her card first, her name first
        ids = [sc.get("id") for sc in scenes]
        if "groom" in ids and "bride" in ids:
            g, b = ids.index("groom"), ids.index("bride")
            if g < b:
                scenes[g], scenes[b] = scenes[b], scenes[g]
        scenes = [_bride_first(sc) if sc.get("id") == "couple" else sc for sc in scenes]
    seen_ids = set()
    for sc, fo in expand_couples(scenes, job_fields):
        jf = fo or job_fields
        keys = sc.get("skip_if_empty")
        if keys and not any(str(jf.get(k) or "").strip() for k in keys):
            continue  # e.g. no hosts typed -> no "Invited by" scene
        if sc.get("repeat") != "events" and _scene_is_empty(sc, jf):
            continue  # nothing of this card was given (e.g. no save-the-date on the printed card)
        again = sc.get("id") in seen_ids and fo is not None  # the second couple's copy of a scene
        seen_ids.add(sc.get("id"))
        if sc.get("repeat") == "events":
            for i, ev in enumerate(events):
                f = dict(jf)
                f.update({k: v for k, v in ev.items() if v is not None})
                tr = sc.get("transition_in", "cut") if i == 0 else sc.get("transition_between", "fadewhite")
                items.append((event_scene(sc, f.get("title", "")), f, tr))
        else:
            items.append((sc, jf, "fade" if again else sc.get("transition_in", "cut")))
    return items


def join_scenes(tpl, clips, music, out_path, align=None):
    """clips: [(path, dur, transition_in)]"""
    TR = {"fade": ("fade", 0.4), "fadewhite": ("fadewhite", 0.5)}
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for p, _, _ in clips:
        cmd += ["-i", str(p)]
    fc = []
    for i in range(len(clips)):
        fc.append(f"[{i}:v]settb=AVTB,fps={tpl['fps']},format=yuv420p[v{i}]")
    acc, length = "v0", clips[0][1]
    for i in range(1, len(clips)):
        _, d_i, tr = clips[i]
        nxt = f"j{i}"
        if tr in TR:
            name, d = TR[tr]
            fc.append(f"[{acc}][v{i}]xfade=transition={name}:duration={d}:offset={length - d:.4f},settb=AVTB,fps={tpl['fps']}[{nxt}]")
            length += d_i - d
        else:
            fc.append(f"[{acc}][v{i}]concat=n=2:v=1:a=0,settb=AVTB,fps={tpl['fps']}[{nxt}]")
            length += d_i
        acc = nxt
    amap = []
    if music and Path(music).exists():
        mdur = probe_duration(music)
        align = align or tpl.get("music_align", "end")
        offset = max(0.0, mdur - length) if align == "end" else 0.0
        if mdur < length:  # a short song repeats until the video ends
            cmd += ["-stream_loop", "-1"]
        cmd += ["-ss", f"{offset:.3f}", "-i", str(music)]
        fade_in = "afade=t=in:d=1.0," if offset > 0 else ""
        fc.append(f"[{len(clips)}:a]{fade_in}afade=t=out:st={max(0, length - 1.5):.3f}:d=1.5,"
                  f"atrim=0:{length:.3f}[a]")
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "128k"]  # music on phones: 128k is plenty
    # The finished video: quality-based with a bitrate ceiling. Without a ceiling, crf 20 on grainy painted
    # backgrounds came out near 6,000 kbps (60-80 MB a video); at 1,600 kbps it measured SSIM 0.995 against a
    # near-lossless reference (no visible difference) at about a quarter of the size, and WhatsApp re-compresses to
    # about this level anyway. Tunable: INVITE_FINAL_CRF, INVITE_FINAL_MAXRATE (e.g. "2500k").
    crf = os.environ.get("INVITE_FINAL_CRF", "22")
    maxrate = os.environ.get("INVITE_FINAL_MAXRATE", "1600k")
    bufsize = f"{int(''.join(c for c in maxrate if c.isdigit()) or 1600) * 2}k"
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[{acc}]"] + amap + [
        "-c:v", "libx264", "-preset", "medium", "-crf", crf, "-maxrate", maxrate, "-bufsize", bufsize,
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-t", f"{length:.3f}", str(out_path)]
    run(cmd)
    return length


# The usual order of the functions, used when dates are missing or two fall on the same day
EVENT_ORDER = [
    r"dholki|dholak|geet|sangeet|sangit",
    r"haldi|manjha|manja|ubtan|mayun|mayoun",
    r"mehndi|mehendi|mehandi|henna|sanchak|sachaq|sachak",
    r"baraat|barat",
    r"nikah|nikkah|nikha|nikaah|shaadi|shadi|wedding",
    r"rukhsati|ruksati|rukhsat|vidaai|bidaai",
    r"valima|walima|reception|dawat",
]
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                       "dec"], 1)}


def _event_rank(title):
    for i, pat in enumerate(EVENT_ORDER):
        if re.search(pat, title or "", re.I):
            return i
    return len(EVENT_ORDER) // 2  # an unknown function goes in the middle, keeping its place among others


def _event_day(date):
    """(year, month, day) from texts like "FRI, 12 FEB 2027", "12th February", "2027-02-12"; None if unclear."""
    d = (date or "").lower()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", d)
    if m:
        return int(m[1]), int(m[2]), int(m[3])
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?([a-z]{3})[a-z]*\.?,?\s*(\d{4})?", d) or \
        re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?", d)
    if not m:
        return None
    a, b, y = m.groups()
    day, mon = (a, b) if a.isdigit() else (b, a)
    if mon[:3] not in _MONTHS:
        return None
    return int(y) if y else 0, _MONTHS[mon[:3]], int(day)


def merge_same_place_events(events):
    """'Nikah after Isha, dinner follows' at one hall is one function, not two cards: a dinner or lunch (or the
    same function again) on the same day at the same place joins the function it follows, its time added to
    that function's time ('AFTER ISHA, DINNER FOLLOWS'). A dinner at another place keeps its own card."""
    def norm(v):
        return re.sub(r"[^a-z0-9]", "", (v or "").lower())

    out = []
    for e in events or []:
        t = (e.get("title") or "").strip()
        meal = re.search(r"(?i)\b(dinner|lunch|khana)\b", t)  # a meal; a Reception or Dawat is a function of its own
        host = None
        for o in out:
            same_place = norm(o.get("venue")) and norm(o.get("venue")) == norm(e.get("venue"))
            same_day = norm(o.get("date")) == norm(e.get("date")) or not norm(e.get("date"))
            ot = (o.get("title") or "").strip()
            base = re.sub(r"(?i)\s*\b(dinner|lunch|khana)\b\s*", " ", t).strip()
            if same_place and same_day and (norm(base) == norm(ot) or (meal and not base)):
                host = o
                break
        if host is None:
            out.append(dict(e))
            continue
        tm = (e.get("time") or "").strip()
        if meal and tm and meal.group(1).lower() not in tm.lower():
            tm = f"{meal.group(1)} {tm}"  # 'FOLLOWS' -> 'DINNER FOLLOWS'
        if tm and norm(tm) not in norm(host.get("time")):
            joined = ", ".join(x for x in ((host.get("time") or "").strip(), tm) if x)
            host["time"] = joined.upper() if (host.get("time") or "").isupper() else joined
        log(f"'{t}' at the same place and day joined '{host.get('title')}'")
    return out


def order_events(events):
    """Puts the functions in order: by date when every one has a readable date, otherwise in the usual order
    (Dholki, Haldi/Manjha, Mehndi/Sanchak, Baraat, Nikah, Rukhsati, Valima). Same day: the usual order."""
    if not events or len(events) < 2:
        return events
    days = [_event_day(e.get("date")) for e in events]
    use_dates = all(days)
    if use_dates and len({d[0] for d in days}) > 1 and any(d[0] == 0 for d in days):
        use_dates = False  # some dates have a year and some not: can't compare them safely
    keyed = [((days[i] if use_dates else (0, 0, 0)), _event_rank(e.get("title")), i, e) for i, e in enumerate(events)]
    return [k[3] for k in sorted(keyed, key=lambda k: k[:3])]


_MONTH_NAMES = {m[:3].lower(): m for m in ("January", "February", "March", "April", "May", "June", "July", "August",
                                             "September", "October", "November", "December")}


def _ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def save_the_date_from_events(fields, events):
    """When the card has no save-the-date of its own, it is made from the functions: "Nikah & Valima" over
    "9th & 11th December 2026". Left as it is when the dates can't be read."""
    f = dict(fields)
    if str(f.get("save_dates") or "").strip() or not events:
        return f
    names, days = [], []
    for e in events:
        t = re.sub(r"\s+(ceremony|function|party|programme|program)$", "", str(e.get("title") or "").strip(), flags=re.I)
        t = t.title() if t.isupper() else t
        if t and t not in names:
            names.append(t)
        parts = _date_parts(e.get("date"))
        if not parts:
            return f
        d = (int(parts[0]), parts[1].lower(), parts[3])
        if d not in days:
            days.append(d)
    join = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " & " + xs[-1]
    year = days[-1][2]
    if len({(m, y) for _, m, y in days}) == 1:  # one month: "9th & 11th December 2026"
        text = f"{join([_ordinal(d) for d, _, _ in days])} {_MONTH_NAMES[days[0][1]]} {year}".strip()
    else:  # "30th Nov, 2nd & 3rd Dec 2026"
        groups = []
        for d, m, _ in days:
            if groups and groups[-1][1] == m:
                groups[-1][0].append(_ordinal(d))
            else:
                groups.append(([_ordinal(d)], m))
        text = f"{', '.join(f'{join(ds)} {m.title()}' for ds, m in groups)} {year}".strip()
    f["save_dates"] = text
    if not str(f.get("save_days") or "").strip():
        f["save_days"] = join(names) if names else ""
    if len(days) > 1 and str(f.get("save_title") or "").strip().lower() == "save the date":
        f["save_title"] = "Save the Dates"
    return f


def _clear_white_box(img):
    """A logo saved without transparency usually sits in a white (or near-white) box: the white that touches the
    picture's edge is made transparent, so the logo sits straight on the card. Logos that already have
    transparency, or that have no white border, are left as they are."""
    a = np.asarray(img)
    if a[..., 3].min() < 250:
        return img
    rgb = a[..., :3].astype(np.int16)
    near_white = (rgb.min(axis=2) >= 236).astype(np.uint8)
    h, w = near_white.shape
    border = np.concatenate([near_white[0], near_white[-1], near_white[:, 0], near_white[:, -1]])
    if border.mean() < 0.9:  # the edge is not white: nothing to remove
        return img
    n, lab = cv2.connectedComponents(near_white, connectivity=4)
    edge_labels = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    box = np.isin(lab, list(edge_labels)).astype(np.uint8)
    alpha = (1 - cv2.GaussianBlur(box.astype(np.float32), (0, 0), 1.0)) * 255
    out = a.copy()
    out[..., 3] = np.minimum(out[..., 3], alpha.astype(np.uint8))
    return Image.fromarray(out, "RGBA")


def shop_end_card(ad, tpl, tname, last, work, seconds=4.0):
    """The videographer's or shop's own card at the very end ("Video invitation by ..."): their name, a line about
    them, phone, address and logo, on the same moving background as the invitation's last card, with a soft panel
    in the background's own tone behind the words. last: (design folder, last scene, its rendered clip).
    Returns (path, seconds, "fade")."""
    name = str(ad.get("name") or "").strip()
    if not name:
        return None
    tdir, scene, last_clip = last
    fonts = font_set(tname, tpl)
    W, H = 1080, 1920
    fps = tpl["fps"]
    bg_path = tdir / (scene.get("background_override") or tpl["background"])
    start = float(scene.get("bg_from", scene.get("start_frame", 0)) / Fraction(fps))
    if not bg_path.exists():  # nothing to move: the last card's own picture
        bg_path, start = Path(last_clip), 0.0
    # the background, as it moves through the card's first seconds (held on its last picture if it is shorter)
    bg = work / "shop_bg.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(bg_path), "-t", f"{seconds:.3f}", "-an",
         "-vf", f"fps={fps},scale={W}:{H},tpad=stop_mode=clone:stop_duration={seconds},trim=duration={seconds},"
                "setpts=PTS-STARTPTS,format=yuv420p",
         "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", str(bg)])
    still = work / "shop_bg.png"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds * 0.6:.2f}", "-i", str(bg), "-frames:v", "1", str(still)])
    frame = np.asarray(Image.open(still).convert("RGB"), np.float32)

    def font(key, size):
        return _font(fonts.get(key) or fonts["serif"], size)

    logo = None
    src = str(ad.get("logo_url") or "").strip()
    if src:
        try:
            path = work / "shop_logo"
            if os.path.exists(src):
                shutil.copy(src, path)
            else:
                with urllib.request.urlopen(src, timeout=20) as fh:
                    path.write_bytes(fh.read())
            logo = _clear_white_box(Image.open(path).convert("RGBA"))
            logo.thumbnail((360, 300), Image.LANCZOS)
        except Exception as e:
            log("could not use the shop logo:", e)
            logo = None
    rows = [("Video invitation by", "caps", 46, "small", 40)]
    if logo:
        rows.append(("__logo__", None, 0, None, 40))
    rows.append((name, "script", 150, "name", 46))
    for key, kind, size in (("tagline", "serif", 54), ("phone", "caps", 60), ("address", "serif", 46)):
        v = str(ad.get(key) or "").strip()
        if v:
            rows.append(((("Call / WhatsApp  " + v) if key == "phone" else v), kind, size,
                         "name" if key == "phone" else "small", 30))

    def fitted(text, kind, size, max_w=780):
        while size > 26 and font(kind, size).getbbox(text)[2] - font(kind, size).getbbox(text)[0] > max_w:
            size -= 4
        return size

    def wrapped(text, kind, size, max_w=780):
        """A long line is broken into several lines (greedy, by words) instead of running off the card."""
        w = lambda t: font(kind, size).getbbox(t)[2] - font(kind, size).getbbox(t)[0]
        if w(text) <= max_w:
            return [text]
        lines, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if cur and w(trial) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            lines.append(cur)
        return lines

    # a little shrinking first (names and phone numbers stay on one line when they can), then new lines
    min_size = {"script": 76, "caps": 44, "serif": 40}
    out_rows = []
    for t, k, z, c, g in rows:
        if t == "__logo__":
            out_rows.append((t, k, z, c, g))
            continue
        z = fitted(t, k, z)
        z = max(z, min_size.get(k, 40)) if k != "caps" or t.startswith("Call") else z
        parts = wrapped(t, k, z)
        for i, part in enumerate(parts):
            out_rows.append((part, k, z, c, g if i == len(parts) - 1 else 16))
    rows = out_rows
    heights = []
    for text, kind, size, _, gap in rows:
        if text == "__logo__":
            heights.append(logo.height + gap)
        else:
            bb = font(kind, size).getbbox(text)
            heights.append(min(bb[3] - bb[1], size * 1.4) + gap)
    block = sum(heights)
    y0 = (H - block) / 2
    # the panel takes the background's own tone where the words go: light pictures get a light, misty panel and
    # the design's dark ink; dark pictures a dark panel and ivory and gold
    region = frame[int(max(0, y0 - 120)):int(min(H, y0 + block + 120)), 90:W - 90]
    tone = region.reshape(-1, 3).mean(0)
    light = float(tone @ np.array([0.299, 0.587, 0.114])) > 140
    look = dict(tpl.get("ink_colors") or {})
    look.update((scene.get("look") or {}).get("ink_colors") or {})
    if light:
        panel_rgb = tuple(int(min(255, c * 0.25 + 255 * 0.75)) for c in tone)
        ink = {"small": tuple(look.get("caps") or look.get("serif") or (70, 50, 30)),
               "name": tuple(look.get("script") or look.get("caps") or (120, 80, 30))}
        # a design whose lettering is cream (made for dark pictures) over a light panel: dark ink instead
        if any(float(np.array(c[:3]) @ np.array([0.299, 0.587, 0.114])) > 150 for c in ink.values()):
            ink = {"small": (72, 46, 30), "name": (128, 62, 26)}
        shadow = None
    else:
        panel_rgb = tuple(int(c * 0.35) for c in tone)
        ink = {"small": (250, 242, 226), "name": (232, 196, 120)}
        shadow = (0, 0, 0, 140)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pad_y = 110
    pw, ph = 960, int(block + 2 * pad_y)
    pm = np.zeros((H, W), np.float32)
    cv2.rectangle(pm, (int((W - pw) / 2), int(y0 - pad_y)), (int((W + pw) / 2), int(y0 - pad_y + ph)), 1.0, -1)
    pm = cv2.GaussianBlur(pm, (0, 0), 50) * (0.72 if light else 0.6)
    panel = np.zeros((H, W, 4), np.uint8)
    panel[..., :3] = panel_rgb
    panel[..., 3] = (pm * 255).astype(np.uint8)
    layer.alpha_composite(Image.fromarray(panel, "RGBA"))
    d = ImageDraw.Draw(layer)
    y = y0
    for (text, kind, size, role, gap), h in zip(rows, heights):
        if text == "__logo__":
            layer.alpha_composite(logo, (int((W - logo.width) / 2), int(y)))
            y += logo.height + gap
            continue
        f = font(kind, size)
        bb = d.textbbox((0, 0), text, font=f)
        x = (W - (bb[2] - bb[0])) / 2 - bb[0]
        if shadow:
            d.text((x + 3, y + 3 - bb[1]), text, font=f, fill=shadow)
        d.text((x, y - bb[1]), text, font=f, fill=tuple(ink[role]) + (255,))
        y += (bb[3] - bb[1]) + gap
    rule = tuple(ink["name"]) + (200,)
    for yy in (y0 - 50, y + 20):  # thin rules above and below the block
        d.line([(W / 2 - 170, yy), (W / 2 + 170, yy)], fill=rule, width=3)
    card = work / "shop_end.png"
    layer.save(card)
    out = work / "shop_end.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(bg), "-loop", "1", "-framerate", str(fps), "-t", f"{seconds:.3f}",
         "-i", str(card), "-filter_complex",
         f"[1:v]format=rgba,fade=t=in:st=0.2:d=0.7:alpha=1[t];[0:v][t]overlay=0:0,format=yuv420p[v]",
         "-map", "[v]", "-t", f"{seconds:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", "-an", str(out)])
    return out, seconds, "fade"


def render_job(job, out_path, preview_path=None):
    tname = job.get("template") or "rose_gold"
    try:
        tpl, tdir, _ = load_design(tname)
    except ValueError:
        have = ", ".join(n for n, _ in list_templates())
        raise ValueError(f"Unknown template '{tname}'. Installed: {have}")

    tpl = apply_text_style(tpl, job.get("text_style"))
    category = job.get("category") or tpl.get("category", "marriage")
    cat = load_categories().get(category, {})
    fields, events = dict(cat.get("defaults", {})), []
    fields.update(tpl.get("defaults", {}))
    cards = job.get("card_image_urls") or ([job["card_image_url"]] if job.get("card_image_url") else [])
    if cards and not job.get("skip_card_reading"):
        got = read_card(cards, category, job.get("ai_quality", "accurate"))
        # a blank from the card never replaces the design's own wording (the dua, "Please save the date", ...)
        fields.update({k: v for k, v in got.get("fields", {}).items() if v is not None and str(v).strip()})
        events = got.get("events", [])
        job["extracted_from_card"] = got  # kept in the result so the app can show/edit it
    fields.update({k: v for k, v in (job.get("fields") or {}).items() if isinstance(v, str) and v.strip()})
    if job.get("events"):
        events = job["events"]
    if not events and any(s.get("repeat") == "events" for s in tpl["scenes"]):
        raise ValueError("Job has no events (date/venue).")
    events = order_events(merge_same_place_events(events))
    fields = save_the_date_from_events(fields, events)

    work = Path(tempfile.mkdtemp(prefix="invite_"))
    qa_log = []
    try:
        clips, last_sc = [], None
        for i, (sc, f, tr) in enumerate(build_scene_list(tpl, fields, events)):
            last_sc = sc
            log(f"scene {i + 1}: {sc['id']}")
            p, d = render_scene(tpl, tdir, sc, f, work, i, name=tname)
            qa = getattr(render_scene, "last_qa", None)
            if qa:
                qa_log.append(qa)
                log(f"  quality {qa['score']}/100" + (f"; fixed: {', '.join(qa['issues'])}" if qa["issues"] else "")
                    + (f"; NEEDS A LOOK: {', '.join(qa['critical'])}" if qa["critical"] else ""))
            clips.append((p, d, tr))
        if isinstance(job.get("shop_ad"), dict):  # the videographer's / shop's card at the end
            try:
                end = shop_end_card(job["shop_ad"], tpl, tname, (tdir, last_sc or {}, clips[-1][0]), work)
                if end:
                    clips.append(end)
            except Exception as e:
                log("could not make the shop's end card:", e)
        op = add_opening(job, tpl, tname, category, fields, clips, work)
        if op:
            clips = [op] + [(clips[0][0], clips[0][1], "cut")] + clips[1:]
        music, align = choose_music(job, tpl, tdir, work)
        length = join_scenes(tpl, clips, music, out_path, align=align)
        log(f"done: {out_path} ({length:.1f}s)")
        if qa_log:
            job["quality"] = {"score": min(q["score"] for q in qa_log),
                              "critical": [f"{q['scene']}: {c}" for q in qa_log for c in q["critical"]]}
        if preview_path:
            make_watermarked(out_path, preview_path, work)
        return out_path
    finally:
        shutil.rmtree(work, ignore_errors=True)


# Openings shown before the first card. A design can name one ("opening": "envelope" or "none"), the order
# can ask for one, else each design gets one by its style number.
OPENINGS_WEDDING = ["envelope", "curtain", "shutters", "scroll", "jaali", "petals", "lanterns", "golddust"]
OPENINGS_PARTY = ["giftbox", "golddust", "petals", "curtain"]
# When an opening's drawing changes, give it a new date here: samples of the designs using it are made again.
OPENING_VERSIONS = {"marblepanel": "2026-11-30 bookmark panel first, doves land, larger names", "envelope": "2026-11-29 filmed envelope, names, slower"}
OPENING_TITLES = {"envelope": "Black and gold envelope", "curtain": "Velvet curtains", "shutters": "Jharokha shutters",
                  "scroll": "Royal scroll", "jaali": "Jaali screen", "petals": "Rose petals",
                  "lanterns": "Lanterns lighting up", "giftbox": "Gift box", "golddust": "Gold dust",
                  "bluepetals": "Blue rose petals", "hallcard": "Card in a palace hall",
                  "bismillah": "Bismillah in gold", "velvetbox": "Emerald velvet box", "haveli": "Haveli doors",
                  "marblepanel": "Marble panel in a courtyard"}


def opening_for(name, tpl, category, asked=None):
    kind = asked or tpl.get("opening")
    if kind in openings.FUNCS or kind in openings.FILMED or kind in openings.OWN or kind == "none":
        return None if kind == "none" else kind
    choices = OPENINGS_WEDDING if category == "marriage" else OPENINGS_PARTY
    code = style_codes().get(name, "QIN000")
    n = int(code[3:]) if code[3:].isdigit() else 0
    return choices[n % len(choices)]


def _names(fields, category):
    """The names written on the card in the envelope opening: ["Ayaan", "Sara"], or one name; None if unknown."""
    if category == "marriage":
        f = tidy_fields(fields)
        a, b = (f.get("groom_short") or "").strip(), (f.get("bride_short") or "").strip()
        father = (f.get("bride_father") or "").strip()
        if a and b and NOT_A_NAME.match(b) and father:  # "Ahmed & Daughter of", her father's name under it
            nice = " ".join(w.title() if w.isupper() and (len(w) > 2 or w.isalpha()) else w for w in father.split())
            return [a, "Daughter of", nice] if len(nice) <= 34 else [a]
        if NOT_A_NAME.match(b):
            b = ""
        got = [n for n in ((b, a) if f.get("host_side") == "bride" else (a, b)) if n and len(n) <= 18]
        return got or None
    for k in ("name", "baby_name", "child_name"):
        v = (fields.get(k) or "").strip()
        if v and len(v) <= 18:
            return [v]
    return None


def _initials(fields, category):
    if category == "marriage":
        a, b = (fields.get("groom_short") or "").strip(), (fields.get("bride_short") or "").strip()
        a, b = a[:1].upper(), ("" if re.match(r"(?i)(daughter|d\s*/\s*o)\b", b) else b[:1].upper())
        return f"{a} & {b}" if a and b else (a or b or "\u2665")
    for k in ("name", "baby_name", "child_name", "bride_short"):
        v = (fields.get(k) or "").strip()
        if v:
            v = re.sub(r"(?i)^baby\s+", "", v)
            return v[:1].upper()
    return "\u2665"


def add_opening(job, tpl, name, category, fields, clips, work):
    """Renders the opening that leads into the first card; returns (path, seconds, transition) or None."""
    kind = opening_for(name, tpl, category, job.get("opening"))
    if not kind or not clips:
        return None
    try:
        first = work / "first_frame.png"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(clips[0][0]), "-frames:v", "1", str(first)])
        out = work / "opening.mp4"
        fonts = font_set(name, tpl)
        secs = openings.render_opening(kind, first, out, _initials(fields, category), fonts["script"],
                                       fonts.get("caps"), fps=tpl["fps"], names=_names(fields, category))
        log(f"opening: {kind}")
        return (out, secs, "cut")
    except Exception as e:  # an opening is a nice extra: never lose the order over it
        log("could not make the opening:", e)
        return None


MUSIC_DIR = ROOT / "music"


def music_library():
    path = MUSIC_DIR / "music.json"
    if not path.exists():
        return []
    return [t for t in json.loads(path.read_text(encoding="utf-8"))["tracks"] if (MUSIC_DIR / f"{t['id']}.m4a").exists()]


def choose_music(job, tpl, tdir, work):
    """The customer's own song, a library track, or the design's own music. Returns (path, align)."""
    url = (job.get("music_url") or "").strip()
    if url:
        if not url.startswith("https://res.cloudinary.com/"):
            raise ValueError("The song must be uploaded through the app.")
        dst = Path(work) / "song_upload"
        try:
            with urllib.request.urlopen(url, timeout=120) as r, open(dst, "wb") as fh:
                shutil.copyfileobj(r, fh)
            song = Path(work) / "song.m4a"  # re-encode: any format the customer had, trimmed to 3 minutes
            run(["ffmpeg", "-v", "error", "-y", "-i", str(dst), "-vn", "-t", "180", "-ac", "2", "-ar", "44100",
                 "-c:a", "aac", "-b:a", "192k", str(song)])
            log("using the customer's own song")
            return song, "start"
        except Exception as e:
            raise ValueError("The song you uploaded could not be used. Try an MP3 or M4A file, or pick music "
                             "from the list.") from e
    mid = (job.get("music_id") or "").strip()
    if mid and (MUSIC_DIR / f"{mid}.m4a").exists():
        log("using library music:", mid)
        return MUSIC_DIR / f"{mid}.m4a", "start"
    if tpl.get("music_id") and (MUSIC_DIR / f"{tpl['music_id']}.m4a").exists():
        return MUSIC_DIR / f"{tpl['music_id']}.m4a", "start"
    return (tdir / tpl["music"] if tpl.get("music") else None), None


def publish_music():
    """Uploads the music library so the app can play samples; returns the list for the catalog."""
    import cloudinary.uploader
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    out = []
    seen = _seen()
    for t in music_library():
        url = _upload_once(MUSIC_DIR / f"{t['id']}.m4a", f"{base}/music/{t['id']}", "video", seen)
        out.append({**t, "url": url})
    _save_seen(seen)
    return out


def make_watermarked(src, dst, work):
    """Smaller copy with a repeated 'Preview' mark: what customers see before paying."""
    W, H = 540, 960
    mark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(mark)
    f = _font(FONTS / "Cinzel-VF.ttf", 24)
    label = "PREVIEW  \u2022  QUICK INVITATIONS"
    tw = int(d.textlength(label, font=f)) + 30
    tile = Image.new("RGBA", (tw, 50), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((15, 10), label, font=f, fill=(255, 255, 255, 140))
    tile = tile.rotate(28, expand=True, resample=Image.BICUBIC)
    for row, y in enumerate(range(-250, H + 100, 230)):
        for x in range(-tile.width, W + tile.width, tile.width + 40):
            mark.alpha_composite(tile, (x + (row % 2) * (tile.width // 2), y))
    # big stamp across the middle, so a screen recording isn't usable as the invitation
    big = _font(FONTS / "Cinzel-VF.ttf", 92)
    bw = int(d.textlength("PREVIEW", font=big)) + 60
    stamp = Image.new("RGBA", (bw, 140), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([4, 4, bw - 4, 136], radius=18, outline=(255, 255, 255, 150), width=5)
    sd.text((30, 16), "PREVIEW", font=big, fill=(255, 255, 255, 150))
    stamp = stamp.rotate(28, expand=True, resample=Image.BICUBIC)
    mark.alpha_composite(stamp, ((W - stamp.width) // 2, (H - stamp.height) // 2))
    d.rectangle([0, H - 70, W, H], fill=(36, 25, 27, 190))
    f2 = _font(FONTS / "Figtree-SemiBold.ttf", 22) if (FONTS / "Figtree-SemiBold.ttf").exists() else _font(FONTS / "Playfair-VF.ttf", 22)
    msg = "Preview \u2013 unlock to download the full video"
    while d.textlength(msg, font=f2) > W - 40 and f2.size > 12:
        f2 = f2.font_variant(size=f2.size - 1)
    mw = d.textlength(msg, font=f2)
    d.text(((W - mw) / 2, H - 47), msg, font=f2, fill=(245, 222, 160, 255))
    mp = Path(work) / "watermark.png"
    mark.save(mp)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(mp), "-filter_complex",
         f"[0:v]scale={W}:{H}[v];[v][1:v]overlay=0:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
         "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(dst)])
    return dst


def job_id_of(job, fallback):
    jid = job.get("id") or fallback
    return re.sub(r"[^A-Za-z0-9_-]+", "-", jid).strip("-") or "invite"


# --------------------------------------------------------------------------- template catalog
MIXES = ROOT / "mixes.json"          # designs made by mixing a base design with other colours, fonts, music...
MIX_OUT = ROOT / "mix_designs"       # where a mixed design keeps its preview and sample records
_design_cache = {}


def _deep_update(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
    return base


def _mixes():
    try:
        st = MIXES.stat()
    except OSError:
        return {}
    key = ("mixes", st.st_mtime, st.st_size)
    if _design_cache.get("mixes_key") != key:
        data = json.loads(MIXES.read_text(encoding="utf-8"))
        _design_cache["mixes"] = {m["name"]: m for m in data.get("mixes", [])}
        _design_cache["mixes_key"] = key
    return _design_cache["mixes"]


def load_design(name, *a, **k):
    tpl, adir, odir = _load_design_raw(name, *a, **k)
    return _readable(tpl), adir, odir


def _readable(tpl):
    """Bigger small lines for every design (guests found addresses and invitation lines hard to read on a phone):
    small text grows most, names and titles stay as they are, and each card's lines spread apart to match."""
    import copy
    t = copy.deepcopy(tpl)
    for sc in t.get("scenes", []):
        words = [x for x in sc.get("slots", []) if x.get("type") in (None, "text")]
        if not words or sc.get("sized_for_phone"):
            continue  # a card already sized for a phone (the typography system) keeps its sizes
        grew = []
        for x in words:
            z = x["size"]
            k = 1.35 if z <= 45 else 1.25 if z <= 60 else 1.15 if z <= 80 else 1.08 if z <= 100 else 1.0
            x["size"], x["_s0"] = int(round(z * k)), z  # _s0/_y0: the original, for crowded cards (render_scene)
            grew.append(k)
        spread = 1 + (sum(grew) / len(grew) - 1) * 0.6
        block = [x for x in sc["slots"] if x.get("type") in (None, "text", "divider", "art")]
        mid = (min(x["y"] for x in block) + max(x["y"] for x in block)) / 2
        for x in block:
            x["_y0"], x["y"] = x["y"], int(mid + (x["y"] - mid) * spread)
    return t


def _load_design_raw(name):
    """(tpl, asset_dir, out_dir): a folder design, or a mix = a base design with some settings changed
    (colours, fonts, opening, music, animation). Asset_dir holds its backgrounds; out_dir its preview/sample."""
    tdir = TEMPLATES / name
    if (tdir / "template.json").exists():
        return json.loads((tdir / "template.json").read_text(encoding="utf-8")), tdir, tdir
    m = _mixes().get(name)
    if not m:
        raise ValueError(f"Unknown design '{name}'")
    base = TEMPLATES / m["base"]
    tpl = json.loads((base / "template.json").read_text(encoding="utf-8"))
    _deep_update(tpl, m.get("set", {}))
    ink = m.get("set", {}).get("ink_colors")
    if ink and m.get("ink_everywhere"):  # stories: recolour every card that has dark lettering; gold cards stay

        def recolour(o):
            if isinstance(o, dict):
                cur = o.get("ink_colors")
                if isinstance(cur, dict) and cur.get("script") and \
                        0.3 * cur["script"][0] + 0.59 * cur["script"][1] + 0.11 * cur["script"][2] < 140:
                    o["ink_colors"] = ink
                for v in o.values():
                    recolour(v)
            elif isinstance(o, list):
                for v in o:
                    recolour(v)
        recolour(tpl["scenes"])
    tpl["name"] = name
    out = MIX_OUT / name
    out.mkdir(parents=True, exist_ok=True)
    return tpl, base, out


def list_templates():
    out = []
    for tj in sorted(TEMPLATES.glob("*/template.json")):
        tpl = json.loads(tj.read_text(encoding="utf-8"))
        if not (tj.parent / tpl.get("background", "background.mp4")).exists():
            log(f"skipping design '{tj.parent.name}': its background video is missing")
            continue
        if tpl.get("hidden"):  # taken off the app: not listed, not drawn (the files stay; remove "hidden" to bring it back)
            continue
        out.append((tj.parent.name, _readable(tpl)))  # the same design load_design() gives, so fingerprints agree
    for name, m in _mixes().items():
        if (TEMPLATES / name).exists() or not (TEMPLATES / m.get("base", "") / "template.json").exists():
            continue
        try:
            out.append((name, load_design(name)[0]))
        except Exception as e:
            log(f"skipping mixed design '{name}':", e)
    return sorted(out, key=lambda t: (t[1].get("order", 100), t[0]))


# ---------- fingerprints: a design is drawn again only when something it uses has changed
def render_version(name):
    """Lettering/layout rules version for this design. render_versions.json maps name patterns to versions
    ({"*": "a", "bw_*": "b"}); a change to "bw_*" redraws only the blue designs."""
    import fnmatch
    try:
        vers = json.loads((ROOT / "render_versions.json").read_text(encoding="utf-8"))
    except Exception:
        vers = {}
    best, blen = vers.get("*", ""), 0
    names = (name, _base_name(name))  # a colour version follows its base design
    for pat, v in vers.items():
        if pat != "*" and not pat.startswith("_") and any(fnmatch.fnmatch(n, pat) for n in names) and len(pat) > blen:
            best, blen = v, len(pat)
    return best


def _base_name(name):
    """The base design a colour version (mixes.json) is made from; a base design is its own base."""
    if (TEMPLATES / name / "template.json").exists():
        return name
    return _mixes().get(name, {}).get("base", name)


def _files_of(tpl, adir):
    """Every file a design reads: backgrounds, pictures, calligraphy, fonts, music."""
    files = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("background", "background_override") and isinstance(v, str):
                    files.add(adir / v)
                elif k == "src" and isinstance(v, str):
                    files.add(ROOT / "art" / v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(tpl)
    fs = tpl.get("font_set")
    for v in (fs.values() if isinstance(fs, dict) else tpl.get("fonts", {}).values()):
        files.add(FONTS / v)
    if tpl.get("music"):
        files.add(adir / tpl["music"])
    return files


# Form fields that only some designs draw. They are left out of every other design's fingerprint, so adding one
# to the order form doesn't redraw all the designs.
FORM_ONLY = {"dua_title": "dua", "dua_text": "dua"}  # field -> the scene id that uses it


def _categories_for_fingerprint(tpl):
    try:
        d = json.loads((ROOT / "categories.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return b""
    used = {sc.get("id") for sc in tpl.get("scenes", [])}
    drop = {k for k, sid in FORM_ONLY.items() if sid not in used}
    if not drop:
        return (ROOT / "categories.json").read_bytes()
    for c in d.get("categories", []):
        for sec in c.get("sections", []):
            sec["fields"] = [f for f in sec.get("fields", []) if f.get("key") not in drop]
        for k in drop:
            c.get("defaults", {}).pop(k, None)
    return (json.dumps(d, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def design_fingerprint(name, tpl, adir, kind="preview"):
    import hashlib
    h = hashlib.sha1(json.dumps(tpl, sort_keys=True).encode("utf-8"))
    for f in sorted(_files_of(tpl, adir), key=str):
        try:
            st = f.stat()
            h.update(f"{f.name}:{st.st_size}:{int(st.st_mtime)}".encode())
        except OSError:
            h.update(f"{f.name}:missing".encode())
    extras = [ROOT / "jobs" / "sample_job.json", ROOT / "categories.json"]
    if kind == "sample":
        extras.append(MUSIC_DIR / "music.json")
        if tpl.get("music_id"):
            extras.append(MUSIC_DIR / f"{tpl['music_id']}.m4a")
    for f in extras:
        try:
            if f.name == "categories.json":
                h.update(_categories_for_fingerprint(tpl))
                continue
            h.update(f.read_bytes() if f.suffix == ".json" else str(f.stat().st_size).encode())
        except OSError:
            pass
    h.update(render_version(name).encode())
    if kind == "sample":
        h.update(str(style_codes().get(name, "")).encode())  # the opening depends on the style number
        try:  # an opening that was redrawn: only the designs using it make their sample again
            ov = OPENING_VERSIONS.get(opening_for(name, tpl, tpl.get("category", "marriage")) or "")
        except Exception:
            ov = None
        if ov:
            h.update(ov.encode())
    return h.hexdigest()[:16]


def _legacy_newest(tpl, adir, extras):
    newest = 0.0
    for f in [adir / "template.json", adir / tpl["background"]] + extras:
        try:
            newest = max(newest, f.stat().st_mtime)
        except OSError:
            pass
    return newest


def preview_is_fresh(name, tpl=None):
    tpl, adir, odir = (tpl, *load_design(name)[1:]) if tpl else load_design(name)
    out, clip = odir / "preview.jpg", odir / "preview.mp4"
    if not (out.exists() and clip.exists()):
        return False
    fp = design_fingerprint(name, tpl, adir)
    meta = odir / "preview.json"
    try:
        return json.loads(meta.read_text(encoding="utf-8")).get("fp") == fp
    except Exception:
        pass
    # previews made before fingerprints: keep them if they are newer than everything they use (once)
    if min(out.stat().st_mtime, clip.stat().st_mtime) > _legacy_newest(
            tpl, adir, [ROOT / "jobs" / "sample_job.json", ROOT / "categories.json", ROOT / "render_style.txt"]):
        meta.write_text(json.dumps({"fp": fp}), encoding="utf-8")
        return True
    return False


def sample_fields(category=None):
    cat = load_categories().get(category or "", {})
    if cat.get("sample"):
        f = dict(cat.get("defaults", {}))
        f.update(cat["sample"].get("fields", {}))
        return f, cat["sample"].get("events", [])
    job = json.loads((ROOT / "jobs" / "sample_job.json").read_text(encoding="utf-8"))
    return job.get("fields", {}), job.get("events", [])


def _still_jpg(clip, at, out, work):
    """One frame of a clip as a 540-px-wide JPEG. Goes through a PNG so videos tagged as limited-range YUV
    (which some ffmpeg builds refuse to write straight to JPEG) work too."""
    from PIL import Image
    png = Path(work) / "_still.png"
    at = max(0.0, min(float(at), probe_duration(clip) - 0.25))  # a time past the end gives no picture at all
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(clip), "-frames:v", "1",
         "-vf", "scale=540:-2", str(png)])
    Image.open(png).convert("RGB").save(out, "JPEG", quality=90)
    if not Path(out).exists():
        raise RuntimeError(f"could not write {out}")


def make_preview(name, force=False):
    """Renders the template's preview scene with the sample details and saves
    preview.jpg (still) and preview.mp4 (short muted loop for the design picker)."""
    tpl, tdir, odir = load_design(name)
    out, clip_out = odir / "preview.jpg", odir / "preview.mp4"
    if not force and preview_is_fresh(name, tpl):
        return out
    fp = design_fingerprint(name, tpl, tdir)
    fields, events = sample_fields(tpl.get("category"))
    merged = dict(tpl.get("defaults", {}))
    merged.update(fields)
    scene_id = tpl.get("preview_scene", tpl["scenes"][0]["id"])
    scene = next(sc for sc in tpl["scenes"] if sc["id"] == scene_id)
    if scene.get("repeat") == "events" and events:
        merged.update(events[0])
    work = Path(tempfile.mkdtemp(prefix="preview_"))
    if tpl.get("preview_events") and scene.get("repeat") == "events":
        try:
            res = _preview_montage(tpl, tdir, scene, merged, events, out, clip_out, work, name)
            (odir / "preview.json").write_text(json.dumps({"fp": fp}), encoding="utf-8")
            return res
        finally:
            shutil.rmtree(work, ignore_errors=True)
    try:
        clip, dur = render_scene(tpl, tdir, scene, merged, work, 0, name=name)
        at = dur * tpl.get("preview_at", 0.7)
        _still_jpg(clip, at, out, work)
        # small looping clip: whole preview scene, 360x640, no sound (~0.5-1 MB)
        # skip the scene's opening flash/fade and stop before its fade-out, so every loop shows the design
        c0, c1 = min(0.9, dur * 0.12), max(dur - 0.8, dur * 0.6)
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{c0:.2f}", "-t", f"{c1 - c0:.2f}", "-i", str(clip),
             "-an", "-vf", "scale=360:-2,fps=24",
             "-c:v", "libx264", "-profile:v", "main", "-preset", "slow", "-crf", "30",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip_out)])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (odir / "preview.json").write_text(json.dumps({"fp": fp}), encoding="utf-8")
    log("preview ready:", name, f"({clip_out.stat().st_size // 1024} KB clip)")
    return out


def _preview_montage(tpl, tdir, scene, merged, events, out, clip_out, work, name=None):
    """Preview for designs that change background per event: a few event cards one after another."""
    parts = []
    for i, title in enumerate(tpl["preview_events"]):
        f = dict(merged)
        f.update(events[-1] if events else {})  # the last sample event (a hall), not the mosque
        f["title"] = title
        clip, dur = render_scene(tpl, tdir, event_scene(scene, title), f, work, i, name=name)
        part = work / f"part{i}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * 0.45:.2f}", "-t", "2.2", "-i", str(clip), "-an",
             "-vf", "scale=360:-2,fps=24", "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p", str(part)])
        if i == 0:
            _still_jpg(clip, dur * 0.7, out, work)
        parts.append(part)
    (work / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"), "-c", "copy",
         "-movflags", "+faststart", str(clip_out)])
    log("preview ready:", out, f"+ montage clip ({clip_out.stat().st_size // 1024} KB)")
    return out


def sample_info(name):
    """{"fp": .., "url": ..} of the design's uploaded full sample video, if any."""
    try:
        p = load_design(name)[2] / "sample.json"
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def sample_is_fresh(name, tpl=None):
    info = sample_info(name)
    if not info.get("url"):
        return False
    if r2_base() and not info["url"].startswith(r2_base()):
        return False  # still on Cloudinary: make it again; it is uploaded to R2 (no Cloudinary credits)
    tpl2, adir, odir = load_design(name)
    tpl = tpl or tpl2
    fp = design_fingerprint(name, tpl, adir, "sample")
    if "fp" in info:
        return info["fp"] == fp
    # samples made before fingerprints: keep them if newer than what they use, and remember that
    if info.get("mtime", 0) >= _legacy_newest(tpl, adir, [ROOT / "categories.json", MUSIC_DIR / "music.json",
                                                          ROOT / "render_style.txt"]):
        (odir / "sample.json").write_text(json.dumps({**info, "fp": fp}), encoding="utf-8")
        return True
    return False


# Quick Invitations' own card at the end of every design's sample video (what customers watch before ordering)
BRAND_AD = {"name": "Quick Invitations", "tagline": "Make your own video invitation in minutes",
            "address": "quickinvitations.vercel.app", "logo_url": str(ROOT / "brand_logo.png")}


def make_sample(name):
    """Renders the whole invitation with the occasion's example details, watermarks it, uploads it and
    remembers its address in sample.json. Customers watch it before ordering."""
    import cloudinary.uploader
    tpl, tdir, odir = load_design(name)
    fields, events = sample_fields(tpl.get("category"))
    if tpl.get("preview_events") and events:  # designs with a scene per event: show several events
        base_ev = events[-1]
        events = order_events([dict(base_ev, title=t) for t in tpl["preview_events"][:4]])
    fp = design_fingerprint(name, tpl, tdir, "sample")
    OUTPUT.mkdir(exist_ok=True)
    full, wm = OUTPUT / f"sample_{name}.mp4", OUTPUT / f"sample_{name}_wm.mp4"
    try:
        render_job({"id": f"sample-{name}", "category": tpl.get("category"), "template": name,
                    "fields": fields, "events": events, "shop_ad": BRAND_AD}, full, preview_path=wm)
        base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
        if r2_base():
            url = r2_upload(wm, f"{base}/templates/{name}_sample.mp4")
        else:
            up = cloudinary.uploader.upload_large(str(wm), resource_type="video", overwrite=True, invalidate=True,
                                                  public_id=f"{base}/templates/{name}_sample")
            url = up["secure_url"]
        (odir / "sample.json").write_text(json.dumps({"fp": fp, "url": url}), encoding="utf-8")
        log("sample video ready:", name)
        return url
    finally:
        for f in (full, wm):
            f.unlink(missing_ok=True)


def on_hold(name):
    """True for a design that keeps its current preview and sample video for now: render_versions.json's
    "_only" lists the designs being redone (e.g. ["mi_story_marble"]) while the others wait for their review.
    A design with no preview or sample yet still gets its first one."""
    import fnmatch
    if os.environ.get("INVITE_REVIEW") == "1":  # reviewing designs: render them as they will be once approved
        return False
    try:
        only = json.loads((ROOT / "render_versions.json").read_text(encoding="utf-8")).get("_only")
    except Exception:
        only = None
    names = (name, _base_name(name))  # colour versions follow their base design's review
    return bool(only) and not any(fnmatch.fnmatch(n, p) for n in names for p in only)


def next_featured_work(skip=()):
    """("preview" | "sample", name) for the first featured design that still needs one, else None."""
    designs = dict(list_templates())
    seen = _seen()
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    for name in featured_designs():
        tpl = designs.get(name)
        if tpl is None or name in skip:
            continue
        held = on_hold(name)
        if f"{base}/templates/{name}" not in seen or (not held and not preview_is_fresh(name, tpl)):
            return "preview", name
        if not sample_info(name).get("url") or (not held and not sample_is_fresh(name, tpl)):
            return "sample", name
    return None


def next_missing_sample(skip=()):
    """The next design whose full sample video is missing or out of date: designs with no sample at all
    first, then those whose sample is older than the design (in the app's order)."""
    # designs of their own before colour variations (mixes), then in the app's order
    def _story(name, tpl):
        try:
            return "story" in name or design_theme(name, tpl) == "Stories"
        except Exception:
            return "story" in name
    todo = [(not _story(name, tpl), bool(sample_info(name).get("url")), not (TEMPLATES / name / "template.json").exists(),
             tpl.get("order", 100), name)
            for name, tpl in list_templates() if name not in skip and not sample_is_fresh(name, tpl)
            and not (on_hold(name) and sample_info(name).get("url"))]
    return min(todo)[4] if todo else None


def style_codes():
    """Every design's fixed style number (QIN001...), shown in the app so customers and shops can name a design.
    A new design gets the next free number, which is saved so it never changes."""
    p = ROOT / "style_codes.json"
    try:
        codes = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        codes = {}
    used = [int(c[3:]) for c in codes.values() if c[3:].isdigit()]
    nxt = max(used, default=0) + 1
    new = False
    for name, tpl in sorted(list_templates(), key=lambda x: (x[1].get("order", 100), x[0])):
        if name not in codes:
            codes[name] = f"QIN{nxt:03d}"
            nxt += 1
            new = True
    if new:
        p.write_text(json.dumps(codes, indent=2) + "\n", encoding="utf-8")
    return codes


# ── Cloudflare R2 for design previews, sample videos and music (owner, 2026-12-15) ──
# Cloudinary's free plan ran out of credits because every visitor loads these files. When R2_ACCOUNT_ID,
# R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET and R2_PUBLIC_URL (the bucket's public https address) are in
# .env, those files go to R2 instead (no download fees). Customers' own videos and card photos stay on Cloudinary.
def r2_base():
    """The bucket's public address when R2 is set up, else ''."""
    need = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "R2_PUBLIC_URL")
    if not all(os.environ.get(k) for k in need):
        return ""
    return os.environ["R2_PUBLIC_URL"].rstrip("/")


def r2_upload(path, key):
    """Uploads one file to the R2 bucket and returns its public address."""
    import boto3, mimetypes
    s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    s3.upload_file(str(path), os.environ["R2_BUCKET"], key,
                   ExtraArgs={"ContentType": ctype, "CacheControl": "public, max-age=600"})
    return f"{r2_base()}/{key}"


def _upload_once(path, public_id, kind, seen):
    """Uploads a preview file unless the same file (same size and time) was uploaded before."""
    st = path.stat()
    key, stamp = public_id, f"{st.st_size}:{int(st.st_mtime)}"
    r2 = r2_base()
    old = seen.get(key, {})
    if old.get("stamp") == stamp and (not r2 or old.get("url", "").startswith(r2)):
        return old["url"]
    if r2:  # new home for these files; an older Cloudinary copy is simply no longer used
        url = r2_upload(path, public_id + path.suffix.lower())
        seen[key] = {"stamp": stamp, "url": url}
        return url
    import cloudinary.uploader
    up = cloudinary.uploader.upload(str(path), public_id=public_id, overwrite=True, invalidate=True,
                                    resource_type=kind)
    seen[key] = {"stamp": stamp, "url": up["secure_url"]}
    return up["secure_url"]


def _seen():
    try:
        return json.loads((OUTPUT / "_uploaded.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_seen(seen):
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "_uploaded.json").write_text(json.dumps(seen), encoding="utf-8")


def upload_preview(name):
    """Uploads a design's preview picture and clip (only if they changed since the last upload)."""
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    odir = load_design(name)[2]
    seen = _seen()
    _upload_once(odir / "preview.jpg", f"{base}/templates/{name}", "image", seen)
    if (odir / "preview.mp4").exists():
        _upload_once(odir / "preview.mp4", f"{base}/templates/{name}_preview", "video", seen)
    _save_seen(seen)


# Themes for the styles list: the app takes turns between them so customers see variety, and filters by them.
THEMES = ["Stories", "Floral & pastel", "Mughal & royal", "Sketch", "Night & gold", "Colourful",
          "Family scenes", "Classic"]
THEME_OF = {"il_floral_arch": "Mughal & royal", "il_ivory_frame": "Mughal & royal", "il_moonlit_arch": "Mughal & royal",
            "il_mughal_courtyard": "Mughal & royal", "il_rose_courtyard": "Mughal & royal",
            "il_royal_doors": "Mughal & royal", "il_rukhsati_doli": "Mughal & royal", "il_valima_hall": "Mughal & royal",
            "golden_doors": "Mughal & royal", "ivory_jharokha": "Mughal & royal", "rose_gold": "Floral & pastel"}
FUNCTIONS = ["Nikah", "Mehndi", "Haldi", "Sangeet", "Baraat", "Valima", "Rukhsati"]


def design_theme(name, tpl):
    tags = set(tpl.get("tags", []))
    if tpl.get("theme"):
        return tpl["theme"]
    if "Story" in tags:
        return "Stories"
    base = _mixes().get(name, {}).get("base", name)
    if base in THEME_OF:
        return THEME_OF[base]
    for tag, theme in (("Sketch", "Sketch"), ("Blue", "Floral & pastel"), ("Floral", "Floral & pastel"),
                       ("Pastel", "Floral & pastel"), ("Family", "Family scenes"), ("Dark", "Night & gold"),
                       ("Colourful", "Colourful")):
        if tag in tags:
            return theme
    return "Classic"


def design_colour(name, tpl):
    """(colour name, swatch hex) for the colour dots; a mix is named after its lettering colour."""
    ink = (tpl.get("ink_colors") or {}).get("script") or [180, 138, 60]
    hexc = "#%02X%02X%02X" % tuple(int(v) for v in ink[:3])
    m = _mixes().get(name)
    if m:
        known = {"Maroon", "Emerald", "Navy", "Plum", "Copper", "Teal", "Silver", "Rose gold", "Ivory", "Champagne"}
        return next((t for t in tpl.get("tags", []) if t in known), "Colour"), hexc
    return "Original", hexc


# ---------- labels in the app's design list: Featured (chosen by hand), New (added in the last NEW_DAYS days),
# Animated (characters or scenes that really move: filmed clips, a walking couple)
NEW_DAYS = 7


def featured_designs():
    """featured.json: a list of design ids to show first, marked Featured. Edit it by hand."""
    try:
        return list(json.loads((ROOT / "featured.json").read_text(encoding="utf-8")))
    except Exception:
        return []


def design_dates(names):
    """The day each design first appeared (design_dates.json). A design not listed yet is new today; colour
    versions take their original design's day unless they have their own."""
    p = ROOT / "design_dates.json"
    try:
        dates = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        dates = {}
    today, mixes, changed = time.strftime("%Y-%m-%d"), _mixes(), False
    for name in names:
        if name not in dates:
            dates[name] = dates.get(mixes.get(name, {}).get("base", ""), today)
            changed = True
    if changed:
        p.write_text(json.dumps(dates, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return dates


def design_is_animated(tpl):
    if tpl.get("animated"):
        return True
    return any(x.get("type") == "clip" for sc in tpl.get("scenes", []) for x in sc.get("slots", []))


def migrate_one_sample_to_r2(skip):
    """When R2 is set up: moves ONE already-made full sample video from Cloudinary to R2 (downloads it once, uploads it,
    points sample.json at the new address). Returns the design's name, or None when none are left. A failed one is
    added to `skip` so the rest carry on. The Cloudinary copy is not deleted."""
    r2 = r2_base()
    if not r2:
        return None
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    for name, _tpl in list_templates():
        if name in skip:
            continue
        info = sample_info(name)
        url = info.get("url", "")
        if not url or url.startswith(r2):
            continue
        tmp = OUTPUT / f"sample_{name}_move.mp4"
        try:
            urllib.request.urlretrieve(url, str(tmp))
            new = r2_upload(tmp, f"{base}/templates/{name}_sample.mp4")
            (load_design(name)[2] / "sample.json").write_text(json.dumps({**info, "url": new}), encoding="utf-8")
            log("sample video moved to R2:", name)
        except Exception as e:
            skip.add(name)
            log("could not move the sample video of", name, "to R2:", str(e)[:120])
        finally:
            tmp.unlink(missing_ok=True)
        return name
    return None


_R2_MIGRATED = [False]


def _migrate_previews_to_r2():
    """Once per run, when R2 is set up: copies each design's existing preview picture and clip from this PC to R2
    (previews that did not change were never re-uploaded, so they would stay on Cloudinary). Nothing is deleted."""
    if _R2_MIGRATED[0] or not r2_base():
        return
    _R2_MIGRATED[0] = True
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    r2, seen, n = r2_base(), _seen(), 0
    for name, _tpl in list_templates():
        odir = load_design(name)[2]
        for key, fname, kind in ((f"{base}/templates/{name}", "preview.jpg", "image"),
                                 (f"{base}/templates/{name}_preview", "preview.mp4", "video")):
            f = odir / fname
            if seen.get(key, {}).get("url", "").startswith(r2) or not f.exists():
                continue
            try:
                _upload_once(f, key, kind, seen)
                n += 1
            except Exception as e:
                log("could not move", key, "to R2:", str(e)[:120])
            if n and n % 25 == 0:
                _save_seen(seen)
    _save_seen(seen)
    log(f"R2: moved {n} preview file(s) from this PC to the R2 bucket")


def publish_catalog():
    """Sends the design list to the app straight away, with every preview uploaded so far. Draws nothing:
    designs whose preview isn't ready yet join the list when it is (see refresh_one_preview)."""
    import cloudinary.uploader
    _migrate_previews_to_r2()
    codes = style_codes()
    seen = _seen()
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    tracks = {t["id"]: t["title"] for t in music_library()}
    catalog, waiting = [], 0
    designs = list_templates()
    dates, featured = design_dates([n for n, _ in designs]), featured_designs()
    new_since = time.strftime("%Y-%m-%d", time.localtime(time.time() - NEW_DAYS * 86400))
    for name, tpl in designs:
        pic = seen.get(f"{base}/templates/{name}", {}).get("url")
        if not pic:
            waiting += 1
            continue
        entry = {
            "id": name,
            "code": codes.get(name, ""),
            "title": tpl.get("title", name.replace("_", " ").title()),
            "description": tpl.get("description", ""),
            "category": tpl.get("category", "marriage"),
            "tags": tpl.get("tags", []),
            "order": tpl.get("order", 100),
            "opening": OPENING_TITLES.get(opening_for(name, tpl, tpl.get("category", "marriage")) or "", ""),
            "music_title": tpl.get("music_title") or tracks.get(tpl.get("music_id"), ""),
            "preview_url": pic,
            "theme": design_theme(name, tpl),
            "events": [f for f in FUNCTIONS if f in tpl.get("tags", [])],
            "group": _mixes().get(name, {}).get("base", name),
            "added": dates.get(name, ""),
            "new": dates.get(name, "") > new_since,
            "featured": name in featured or tpl.get("featured", False),
            "featured_rank": featured.index(name) if name in featured else None,
            "animated": design_is_animated(tpl),
        }
        entry["colour"], entry["swatch"] = design_colour(name, tpl)
        clip = seen.get(f"{base}/templates/{name}_preview", {}).get("url")
        if clip:
            entry["preview_video_url"] = clip
        info = sample_info(name)
        if info.get("url"):  # an older sample stays on show until the new one is ready
            entry["sample_video_url"] = info["url"]
        catalog.append(entry)
    import hashlib
    digest = hashlib.sha1(json.dumps(catalog, sort_keys=True).encode()).hexdigest()
    if digest == getattr(publish_catalog, "last", None):
        return catalog  # nothing changed since the last time: nothing to send
    OUTPUT.mkdir(exist_ok=True)
    tmp = OUTPUT / "_catalog.json"
    tmp.write_text(json.dumps({"templates": catalog, "updated": time.strftime("%Y-%m-%dT%H:%M:%S")},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        cloudinary.uploader.upload(str(tmp), resource_type="raw", public_id=f"{base}/templates/catalog.json",
                                   overwrite=True, invalidate=True)
    except Exception as e:  # Cloudinary is retired/disabled: the app takes the list from the site API below
        if not getattr(publish_catalog, "warned", False):
            log("catalog.json not sent to Cloudinary (skipped):", str(e)[:120])
            publish_catalog.warned = True
    if api_enabled():
        cats = [c for c in load_categories().values()]
        try:
            music = publish_music()
        except Exception as e:
            log("could not upload the music library:", e)
            music = []
        api_post("/api/worker/catalog", {"categories": cats, "templates": catalog, "music": music})
    publish_catalog.last = digest
    log(f"published {len(catalog)} design(s)" + (f"; {waiting} more waiting for their preview" if waiting else ""))
    return catalog


def next_stale_preview(skip=()):
    """The next design whose preview is missing (first) or out of date, in the app's order."""
    todo = []
    seen = _seen()
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    first = set()
    try:  # preview_first.json (next to this file) lists designs to redraw before all the others
        first = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview_first.json"), encoding="utf-8")))
    except Exception:
        pass
    for name, tpl in list_templates():
        if name in skip:
            continue
        try:
            if on_hold(name) and f"{base}/templates/{name}" in seen:
                continue  # waits for its review: keeps the preview it has
            if preview_is_fresh(name, tpl):
                if f"{base}/templates/{name}" in seen:
                    continue
                return name  # drawn but never uploaded (e.g. the worker stopped in between): upload it now
        except Exception:
            pass
        odir = load_design(name)[2]
        todo.append((0 if name in first else 1, (odir / "preview.jpg").exists(), tpl.get("order", 100), name))
    return min(todo)[3] if todo else None


def refresh_one_preview(skip=()):
    """Draws and uploads one missing or out-of-date preview. Returns its name, or None when all are fresh."""
    name = next_stale_preview(skip)
    if name:
        make_preview(name)
        upload_preview(name)
    return name


def publish_templates():
    """Old entry point: brings every preview up to date, then publishes (used by the 'publish' command)."""
    while refresh_one_preview():
        pass
    return publish_catalog()


# --------------------------------------------------------------------------- app server (orders queue)
def api_enabled():
    return bool(os.environ.get("INVITE_API_URL", "").strip() and os.environ.get("WORKER_SECRET", "").strip())


def api_post(path, data, timeout=60):
    url = os.environ["INVITE_API_URL"].rstrip("/") + path
    req = urllib.request.Request(url, data=json.dumps(data).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["WORKER_SECRET"].strip(),
        "User-Agent": "invite-worker"})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        return json.loads(fh.read().decode("utf-8") or "{}")


# ── keeping storage in check (owner, 2026-12-07) ──
# Finished videos and previews are deleted INVITE_KEEP_DAYS days after they were made (default 30; 0 = never), so
# Cloudinary's free plan doesn't fill up. Only this app's own folders (<base>/final/ and <base>/previews/) are
# touched, at most every 6 hours, while the worker is idle. Customers should download their video within that time.
_last_prune = [0.0]
def prune_old_videos(base):
    try:
        days = float(os.environ.get("INVITE_KEEP_DAYS", "14") or 0)
    except ValueError:
        days = 30.0
    if days <= 0 or time.time() - _last_prune[0] < 6 * 3600:
        return
    _last_prune[0] = time.time()
    import datetime
    import cloudinary.api
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    gone = 0
    for folder in (f"{base}/final/", f"{base}/previews/"):
        old, cursor = [], None
        for _ in range(40):
            kw = {"type": "upload", "resource_type": "video", "prefix": folder, "max_results": 500}
            if cursor:
                kw["next_cursor"] = cursor
            res = cloudinary.api.resources(**kw)
            for r in res.get("resources", []):
                made = datetime.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
                if made < cutoff and r["public_id"].startswith(folder):
                    old.append(r["public_id"])
            cursor = res.get("next_cursor")
            if not cursor:
                break
        for i in range(0, len(old), 100):
            cloudinary.api.delete_resources(old[i:i + 100], resource_type="video", invalidate=True)
        gone += len(old)
    if r2_base():  # the same keep-days rule for customers' videos stored in R2
        try:
            import boto3
            s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                              aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                              aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
            for folder in (f"{base}/final/", f"{base}/previews/"):
                old = []
                for page in s3.get_paginator("list_objects_v2").paginate(Bucket=os.environ["R2_BUCKET"], Prefix=folder):
                    for o in page.get("Contents", []):
                        if o["LastModified"] < cutoff and o["Key"].startswith(folder):
                            old.append({"Key": o["Key"]})
                for i in range(0, len(old), 500):
                    s3.delete_objects(Bucket=os.environ["R2_BUCKET"], Delete={"Objects": old[i:i + 500]})
                gone += len(old)
        except Exception as e:
            log("could not tidy old R2 videos:", e)
    if gone:
        log(f"storage: deleted {gone} videos and previews older than {days:g} days")



def mode_api(interval):
    """Takes orders from the app server, renders them, uploads a watermarked preview
    and the clean video (at an unguessable address) and reports back."""
    import secrets
    import cloudinary.uploader
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    OUTPUT.mkdir(exist_ok=True)
    # a second machine that only makes customers' videos: no design list, previews or sample videos (the
    # main machine looks after those, so the two never redo each other's work)
    orders_only = os.environ.get("INVITE_ORDERS_ONLY", "0") == "1"
    if not orders_only:
        try:
            publish_catalog()  # straight away, with the previews already made; missing ones follow below
        except Exception:
            log("could not publish the design list:")
            traceback.print_exc()
    # The database (Neon free plan) sleeps after ~5 minutes without requests. Checking only every
    # INVITE_IDLE_POLL_MINUTES while idle lets it sleep; right after an order we check often, because
    # the database is awake anyway and more orders tend to follow.
    idle = max(1.0, float(os.environ.get("INVITE_IDLE_POLL_MINUTES", "15"))) * 60
    busy_until = time.time() + 300
    samples_on = (os.environ.get("INVITE_SAMPLE_VIDEOS", "0") == "1" or bool(r2_base())) and not orders_only
    failed = set()
    failed_move = set()  # sample videos that could not be moved to R2 (tried again after a restart)
    new_previews = 0

    code_files = [Path(__file__).resolve(), Path(__file__).resolve().parent / "openings.py"]
    code_stamp = [f.stat().st_mtime if f.exists() else 0 for f in code_files]

    def _restart_if_updated():
        """A new worker.py/openings.py was copied in: start the new version and stop this one. Only called
        between orders, so no customer's video is ever cut off."""
        now = [f.stat().st_mtime if f.exists() else 0 for f in code_files]
        if now == code_stamp:
            return
        time.sleep(3)  # let the copy finish
        try:
            compile(code_files[0].read_text(encoding="utf-8"), str(code_files[0]), "exec")
        except SyntaxError as e:
            log("the new worker.py has an error, keeping the running version:", e)
            code_stamp[:] = now
            return
        log("new worker version found: restarting itself (no order is running)")
        subprocess.Popen([sys.executable] + sys.argv, cwd=str(ROOT))
        sys.exit(0)

    pending = [False]

    def _publish_quietly(now=False):
        """Tell the site about new previews and samples: at most every 15 minutes while a batch of them is being
        made (the list holds every design, so sending it after each one is wasteful), and once more when the
        batch is done (now=True)."""
        pending[0] = True
        if not now and time.time() - last_sent[0] < 900:
            return
        try:
            publish_catalog()
            pending[0] = False
            last_sent[0] = time.time()
        except Exception as e:
            log("could not publish the design list:", e)

    last_sent = [time.time()]

    log(f"taking orders from {os.environ['INVITE_API_URL']} (every {interval}s when busy, "
        f"every {idle / 60:g} min when idle)" + (", orders only" if orders_only else ""))
    while True:
        try:
            job = api_post("/api/worker/next", {}).get("job")
        except Exception as e:
            log("server not reachable:", e)
            time.sleep(60)
            continue
        if not job:
            _restart_if_updated()
            if time.time() >= busy_until and not orders_only:
                # idle: the featured designs first (featured.json order), each with its preview and its full
                # sample video, so the designs shown at the top of the app are always complete
                try:
                    first = next_featured_work(failed)
                except Exception:
                    traceback.print_exc()
                    first = None
                if first and first[0] == "sample" and not samples_on:
                    failed.add(first[1])  # sample videos are switched off: skip, previews carry on
                    continue
                if first:
                    what, fname = first
                    try:
                        if what == "preview":
                            make_preview(fname)
                            upload_preview(fname)
                        else:
                            make_sample(fname)
                        _publish_quietly()
                    except Exception as e:
                        log(f"could not make the {what} for", fname, ":", e)
                        failed.add(fname)
                    continue
                # then bring the other previews up to date (one at a time, so orders are never kept waiting);
                # the app's list is updated every few previews and whenever they are all done
                try:
                    pname = next_stale_preview(failed)
                except Exception:
                    traceback.print_exc()
                    pname = None
                if pname:
                    try:
                        make_preview(pname)
                        upload_preview(pname)
                        new_previews += 1
                    except Exception as e:
                        log("could not make the preview for", pname, ":", e)
                        failed.add(pname)
                    _publish_quietly()
                    continue
            if time.time() >= busy_until and samples_on:
                try:
                    name = next_missing_sample(failed)
                except Exception:
                    name = None
                if name:  # idle: make one design's full sample video, then tell the site
                    try:
                        make_sample(name)
                        _publish_quietly()
                    except Exception as e:
                        log("could not make the sample video for", name, ":", e)
                        failed.add(name)  # skip this design until the worker restarts; carry on with the rest
                    continue
            if time.time() >= busy_until and r2_base() and os.environ.get("INVITE_MOVE_SAMPLES") == "1":
                # idle: move the already-made sample videos from Cloudinary to R2, one at a time (off unless
                # INVITE_MOVE_SAMPLES=1: it downloads each video from Cloudinary, which uses Cloudinary bandwidth)
                try:
                    if migrate_one_sample_to_r2(failed_move):
                        pending[0] = True
                        _publish_quietly()
                        continue
                except Exception:
                    traceback.print_exc()
            if pending[0]:  # nothing more to make: send what the last batch added
                _publish_quietly(now=True)
            if not orders_only:  # idle: the storage rule (one machine looks after it)
                try:
                    prune_old_videos(base)
                except Exception as e:
                    log("could not tidy old videos:", e)
            wait = interval if time.time() < busy_until else idle
            time.sleep(wait)
            continue
        busy_until = time.time() + 300
        jid = job_id_of(job, "order")
        log("order", jid, job.get("category"), job.get("template"))
        out, prev = OUTPUT / f"{jid}.mp4", OUTPUT / f"{jid}_preview.mp4"
        try:
            render_job(job, out, preview_path=prev)
            if r2_base():  # customers' videos go to R2 too (no Cloudinary credits used)
                pu = r2_upload(prev, f"{base}/previews/{jid}.mp4")
                fu = r2_upload(out, f"{base}/final/{jid}-{secrets.token_hex(12)}.mp4")
            else:
                upp = cloudinary.uploader.upload_large(str(prev), resource_type="video",
                                                       public_id=f"{base}/previews/{jid}", overwrite=True)
                upf = cloudinary.uploader.upload_large(str(out), resource_type="video", overwrite=True,
                                                       public_id=f"{base}/final/{jid}-{secrets.token_hex(12)}")
                pu, fu = upp["secure_url"], upf["secure_url"]
            crit = (job.get("quality") or {}).get("critical") or []
            done = {"id": job["id"], "preview_url": pu, "final_url": fu,
                    "extracted": job.get("extracted_from_card")}
            if crit and os.environ.get("INVITE_HOLD_ON_CRITICAL", "1") != "0":
                # the quality check found something it could not fix: the video waits for a look in the
                # admin's "Held videos" (release it, or make it again) instead of going to the customer
                done.update(hold=True, review_note="Quality check: " + "; ".join(crit)[:480])
            api_post("/api/worker/complete", done)
            log("held for a quality look" if done.get("hold") else "ready", jid, *(["-", "; ".join(crit)] if crit else []))
            busy_until = time.time() + 300
        except Exception as e:
            traceback.print_exc()
            try:
                api_post("/api/worker/fail", {"id": job["id"], "error": str(e)[:480]})
            except Exception:
                traceback.print_exc()
        finally:
            if (job.get("quality") or {}).get("critical") and out.exists():
                try:  # a held video stays on the PC (output/held) so it can be looked at frame by frame
                    (OUTPUT / "held").mkdir(exist_ok=True)
                    shutil.move(str(out), str(OUTPUT / "held" / out.name))
                except Exception:
                    pass
            for f in (out, prev):
                f.unlink(missing_ok=True)



def mode_qa(names, out_dir=None):
    """Audits designs as customers will see them: every card drawn with the occasion's sample details (one card
    per function), each scored by quality_pass; writes a picture of every card with its score and a report.
        python worker.py qa mi_story_marble il_story_sagearch     (or: python worker.py qa --all)"""
    out_dir = Path(out_dir or OUTPUT / "qa")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in names:
        try:
            tpl, tdir, _ = load_design(name)
        except Exception as e:
            log("qa: skipping", name, e)
            continue
        fields, events = sample_fields(tpl.get("category"))
        if tpl.get("preview_events") and events:
            events = order_events([dict(events[-1], title=t) for t in tpl["preview_events"][:4]])
        merged = dict(load_categories().get(tpl.get("category", "marriage"), {}).get("defaults", {}))
        merged.update(tpl.get("defaults", {}))
        merged.update(fields)
        merged = save_the_date_from_events(merged, events)
        work = Path(tempfile.mkdtemp(prefix="qa_"))
        shots, reports = [], []
        try:
            for i, (sc, f, _) in enumerate(build_scene_list(tpl, merged, events)):
                clip, dur = render_scene(tpl, tdir, sc, f, work, i, name=name)
                q = getattr(render_scene, "last_qa", None) or {"scene": sc.get("id"), "score": 0, "issues": [],
                                                                 "critical": ["not checked"]}
                q["title"] = f.get("title", "") if sc.get("repeat") == "events" else ""
                reports.append(q)
                shot = work / f"shot_{i:02d}.jpg"
                run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * 0.86:.2f}", "-i", str(clip), "-frames:v", "1",
                     "-strict", "unofficial", "-vf", "scale=270:480", str(shot)])
                shots.append(shot)
        except Exception as e:
            log("qa:", name, "failed:", e)
            traceback.print_exc()
        if shots:  # a contact sheet: every card with its score under it
            W, H, cols = 270, 480, min(6, len(shots))
            sheet = Image.new("RGB", (W * cols, (H + 34) * ((len(shots) + cols - 1) // cols)), (255, 255, 255))
            d = ImageDraw.Draw(sheet)
            for k, (sh, q) in enumerate(zip(shots, reports)):
                x, y = (k % cols) * W, (k // cols) * (H + 34)
                sheet.paste(Image.open(sh), (x, y))
                tag = f"{q['scene']} {q.get('title', '')}"[:22] + f"  {q['score']}"
                d.text((x + 6, y + H + 8), tag + ("  !" if q["critical"] else ""),
                       fill=(180, 20, 20) if q["critical"] else (30, 30, 30))
            sheet.save(out_dir / f"{name}.jpg", quality=88)
        shutil.rmtree(work, ignore_errors=True)
        low = min((q["score"] for q in reports), default=0)
        crit = [f"{q['scene']}{(' ' + q['title']) if q.get('title') else ''}: {c}" for q in reports for c in q["critical"]]
        rows.append({"design": name, "lowest": low, "average": round(sum(q["score"] for q in reports) / max(1, len(reports))),
                     "critical": crit, "cards": reports})
        log(f"qa {name}: lowest {low}/100" + (f", NEEDS A LOOK: {'; '.join(crit)}" if crit else ""))
    (out_dir / "report.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = ["| Design | Lowest | Average | Needs a look |", "|---|---|---|---|"]
    lines += [f"| {r['design']} | {r['lowest']} | {r['average']} | {'; '.join(r['critical']) or '-'} |" for r in rows]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


# --------------------------------------------------------------------------- modes
def mode_run(path):
    job = json.loads(Path(path).read_text(encoding="utf-8"))
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / f"{job_id_of(job, Path(path).stem)}.mp4"
    render_job(job, out)
    print(out)


def mode_watch_folder(folder, interval):
    folder = Path(folder)
    for sub in ("done", "failed"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    log("watching", folder)
    while True:
        for jf in sorted(folder.glob("*.json")):
            try:
                job = json.loads(jf.read_text(encoding="utf-8"))
                out = OUTPUT / f"{job_id_of(job, jf.stem)}.mp4"
                render_job(job, out)
                shutil.move(str(jf), folder / "done" / jf.name)
            except Exception:
                log("FAILED", jf.name)
                traceback.print_exc()
                (folder / "failed" / (jf.stem + ".error.txt")).write_text(traceback.format_exc())
                shutil.move(str(jf), folder / "failed" / jf.name)
        time.sleep(interval)


def mode_watch_cloudinary(interval):
    import cloudinary, cloudinary.api, cloudinary.uploader  # reads CLOUDINARY_URL from the environment
    if not os.environ.get("CLOUDINARY_URL"):
        sys.exit("Set CLOUDINARY_URL in .env (Cloudinary dashboard > API Keys).")
    if api_enabled():
        return mode_api(interval)
    base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
    pending, processing, done, failed = (f"{base}/jobs/{s}" for s in ("pending", "processing", "done", "failed"))
    videos = f"{base}/videos"
    OUTPUT.mkdir(exist_ok=True)
    try:
        publish_templates()
    except Exception:
        log("could not publish the template list (the app will show only the default design):")
        traceback.print_exc()
    log(f"polling Cloudinary for raw files under {pending}/ every {interval}s")

    def upload_json(obj, public_id):
        tmp = OUTPUT / "_result.json"
        tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
        return cloudinary.uploader.upload(str(tmp), resource_type="raw", public_id=public_id, overwrite=True)

    while True:
        try:
            res = cloudinary.api.resources(type="upload", resource_type="raw", prefix=pending + "/", max_results=50)
            items = sorted(res.get("resources", []), key=lambda r: r.get("created_at", ""))
        except Exception:
            traceback.print_exc()
            items = []
        for r in items:
            pid = r["public_id"]
            name = pid.split("/")[-1]
            stem = name[:-5] if name.endswith(".json") else name
            try:  # claim the job; fails if another worker already took it
                claimed = cloudinary.uploader.rename(pid, f"{processing}/{name}", resource_type="raw")
            except Exception:
                continue
            try:
                with urllib.request.urlopen(claimed["secure_url"]) as fh:
                    job = json.loads(fh.read().decode("utf-8"))
                jid = job_id_of(job, stem)
                log("job", jid)
                out = OUTPUT / f"{jid}.mp4"
                render_job(job, out)
                up = cloudinary.uploader.upload_large(str(out), resource_type="video",
                                                      public_id=f"{videos}/{jid}", overwrite=True)
                job.update(status="done", video_url=up["secure_url"], finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
                upload_json(job, f"{done}/{jid}.result.json")
                cloudinary.uploader.destroy(claimed["public_id"], resource_type="raw")
                log("uploaded", up["secure_url"])
            except Exception as e:
                traceback.print_exc()
                try:
                    upload_json({"status": "failed", "error": str(e), "job_file": claimed.get("secure_url")},
                                f"{failed}/{stem}.result.json")
                    cloudinary.uploader.rename(claimed["public_id"], f"{failed}/{name}", resource_type="raw",
                                               overwrite=True)
                except Exception:
                    traceback.print_exc()
        try:
            prune_old_videos(base)  # the storage rule, at most every 6 hours
        except Exception as e:
            log("could not tidy old videos:", e)
        time.sleep(interval)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("run"); a.add_argument("job")
    b = sub.add_parser("watch-folder"); b.add_argument("folder"); b.add_argument("--interval", type=int, default=5)
    c = sub.add_parser("watch-cloudinary"); c.add_argument("--interval", type=int, default=10)
    sub.add_parser("previews", help="make preview.jpg for every template (local only)")
    qq = sub.add_parser("qa", help="audit designs: every card scored, contact sheets + report in output/qa")
    qq.add_argument("designs", nargs="*")
    qq.add_argument("--all", action="store_true")
    sub.add_parser("publish-templates", help="upload previews + catalog.json so the app lists the designs")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found. Install it and make sure it is on PATH (see README).")
    if args.mode == "qa":
        names = [n for n, _ in list_templates() if not n.startswith("mx_")] if args.all else args.designs
        mode_qa(names)
        return
    if args.mode == "run":
        mode_run(args.job)
    elif args.mode == "previews":
        for name, _ in list_templates():
            print(make_preview(name, force=True))
    elif args.mode == "publish-templates":
        publish_templates()
    elif args.mode == "watch-folder":
        mode_watch_folder(args.folder, args.interval)
    else:
        mode_watch_cloudinary(args.interval)


if __name__ == "__main__":
    main()
# designs bd_animals, bd_peony, bd_blackgold added (birthday)
# designs cs_lav_story added (lavender card story)
# designs cs_dk_story added (dark jewelled card story, tracked text)
