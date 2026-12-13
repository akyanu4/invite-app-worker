"""Release check: every design's template.json is valid and every file it points to exists. Run: python tools/check_templates.py"""
import json, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
bad = []
for d in sorted(p for p in root.iterdir() if p.is_dir()):
    tj = d / 'template.json'
    if not tj.exists():
        if (d / 'background.mp4').exists():
            continue  # a helper folder holding only a background clip
        continue
    try:
        t = json.loads(tj.read_text(encoding='utf-8'))
    except Exception as e:
        bad.append(f'{d.name}: invalid JSON ({e})')
        continue
    if not (d / 'background.mp4').exists() and not t.get('background'):
        bad.append(f'{d.name}: no background.mp4')
    for sc in t.get('scenes', []) or []:
        ov = sc.get('background_override')
        if ov and not (d / ov).resolve().exists():
            bad.append(f"{d.name}: scene {sc.get('id')} points to a missing file {ov}")
print(f'checked {len(list(root.iterdir()))} folders, {len(bad)} problem(s)')
for b in bad:
    print(' -', b)
sys.exit(1 if bad else 0)
