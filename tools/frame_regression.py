"""Catch a design that broke: compare each design's current preview.jpg with an approved copy.

  python tools/frame_regression.py approve [name ...]   # save today's previews as the approved ones (worker/golden/)
  python tools/frame_regression.py check [name ...]     # compare; exits 1 when a design changed more than the limit

Run `check` on the PC after a worker or template change and before deploying. A design that changes on purpose is
approved again afterwards. Uses small greyscale copies, so a slightly different video encode does not trip it."""
import shutil, sys
from pathlib import Path
from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
# on the worker PC this file sits next to worker.py; in the repo it is in tools/
ROOT = HERE if (HERE / 'worker.py').exists() else HERE.parent / 'worker'
GOLD = ROOT / 'golden'
LIMIT = 12.0  # mean difference (0-255) above which a design counts as changed


def previews():
    out = ROOT / 'output'
    return {p.parent.name: p for p in sorted(out.glob('*/preview.jpg'))} if out.exists() else {}


def small(p):
    return Image.open(p).convert('L').resize((90, 160))


def main():
    mode, names = (sys.argv[1] if len(sys.argv) > 1 else 'check'), set(sys.argv[2:])
    cur = {n: p for n, p in previews().items() if not names or n in names}
    if mode == 'approve':
        GOLD.mkdir(exist_ok=True)
        for n, p in cur.items():
            shutil.copy(p, GOLD / f'{n}.jpg')
        print(f'approved {len(cur)} design preview(s)')
        return 0
    bad, new = [], []
    for n, p in cur.items():
        g = GOLD / f'{n}.jpg'
        if not g.exists():
            new.append(n)
            continue
        d = ImageChops.difference(small(p), small(g))
        mean = sum(d.getdata()) / (90 * 160)
        if mean > LIMIT:
            bad.append((n, mean))
    print(f'checked {len(cur) - len(new)} design(s); {len(new)} without an approved copy; {len(bad)} changed')
    for n, m in bad:
        print(f' - {n}: changed by {m:.1f}')
    return 1 if bad else 0


sys.exit(main())
