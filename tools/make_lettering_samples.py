"""The pictures in the app's lettering picker (app/assets/lettering/font_<i>.png), one per customer choice in
worker.CUSTOMER_FONT_SETS, drawn with the worker's own lettering so they match the videos.
    python tools/make_lettering_samples.py"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("CLOUDINARY_URL", "cloudinary://1:2@demo")
sys.path.insert(0, str(ROOT / "worker"))
import worker  # noqa: E402
from PIL import Image  # noqa: E402

W, H = 480, 170
PAPER = (249, 244, 236)
OUT = ROOT / "app" / "assets" / "lettering"
SCALE = 2  # drawn at twice the size, then reduced, so the fine strokes stay smooth


def sample(k, path):
    fs = {key: worker.FONTS / v for key, v in {**worker.FONT_SETS[k]}.items()}
    title = fs.get("title", fs["serif"])
    work = Path(tempfile.mkdtemp())
    rows = [("Ayaan & Sara", fs["script"], 64, (120, 28, 58)),
            ("PEARL PALACE HALL", fs["caps"], 24, (150, 112, 48)),
            ("Friday, 12th February", fs["serif"], 22, (58, 42, 30))]
    if not worker._is_script(fs["script"]):  # a serif for names (Playfair): set as a heading
        rows[0] = ("Ayaan & Sara", title, 50, (120, 28, 58))
    big = Image.new("RGB", (W * SCALE, H * SCALE), PAPER)
    pics = []
    for i, (text, font, size, col) in enumerate(rows):
        p = work / f"r{i}.png"
        size = int(size * worker.FONT_SCALE.get(Path(font).name, 1.0) * SCALE)
        worker.text_png(text, font, size, (W - 30) * SCALE, p, col)
        im = Image.open(p).convert("RGBA")
        ink = worker._ink_box(p) or (0, 0, im.width, im.height)
        pics.append(im.crop(ink))
    gap = 16 * SCALE
    total = sum(p.height for p in pics) + gap * (len(pics) - 1)
    y = (H * SCALE - total) // 2
    for p in pics:
        big.paste(p, ((W * SCALE - p.width) // 2, y), p)
        y += p.height + gap
    big.resize((W, H), Image.LANCZOS).save(path)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for i, k in enumerate(worker.CUSTOMER_FONT_SETS):
        sample(k, OUT / f"font_{i}.png")
        print("wrote", OUT / f"font_{i}.png")
