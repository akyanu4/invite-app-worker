"""Colour versions for every design: written to worker/mixes.json. The worker treats each one as a design of its
own (its own style number) that shares the original's background video; the app shows them as colour dots.

    python tools/make_mixes.py

Light designs get dark lettering colours, dark (gold-on-night) designs get light metallic ones, colourful
Mehndi/Haldi designs the three that read on yellow and green. In stories only the cards with dark lettering
change colour (gold cards on night paintings stay gold). Re-running keeps every existing version (so style
numbers never change) and only adds the missing colours.
"""
import json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker'
DARK_INKS = {  # script, caps, serif, art  (RGB) for light backgrounds
    'Maroon': {'script': [126, 30, 52], 'caps': [104, 74, 32], 'serif': [88, 58, 42], 'art': [150, 108, 40]},
    'Emerald': {'script': [16, 96, 72], 'caps': [28, 72, 54], 'serif': [36, 66, 54], 'art': [50, 110, 70]},
    'Navy': {'script': [26, 50, 110], 'caps': [30, 44, 80], 'serif': [40, 52, 80], 'art': [40, 70, 130]},
    'Plum': {'script': [100, 32, 96], 'caps': [84, 44, 78], 'serif': [74, 46, 70], 'art': [120, 60, 110]},
    'Copper': {'script': [150, 72, 44], 'caps': [118, 70, 40], 'serif': [96, 62, 44], 'art': [160, 100, 50]},
    'Teal': {'script': [22, 104, 140], 'caps': [28, 52, 96], 'serif': [34, 70, 110], 'art': [28, 84, 128]},
}
LIGHT_INKS = {  # for dark backgrounds (the originals are gold)
    'Silver': {'script': [226, 230, 238], 'caps': [205, 210, 222], 'serif': [214, 218, 228], 'art': [200, 206, 220]},
    'Rose gold': {'script': [240, 182, 166], 'caps': [226, 168, 150], 'serif': [234, 196, 184], 'art': [228, 160, 140]},
    'Ivory': {'script': [248, 240, 220], 'caps': [236, 226, 200], 'serif': [242, 234, 214], 'art': [232, 218, 186]},
    'Champagne': {'script': [238, 214, 160], 'caps': [222, 196, 140], 'serif': [232, 214, 176], 'art': [214, 186, 120]},
}
COLOURFUL = ['Maroon', 'Emerald', 'Plum']
OPEN_W = ['envelope', 'curtain', 'shutters', 'scroll', 'jaali', 'petals', 'lanterns', 'golddust']
OPEN_P = ['giftbox', 'golddust', 'petals', 'curtain']
REVEALS = {'blur': 'soft focus', 'swoosh': 'gliding lines', 'letters': 'letter by letter'}
MUSIC = ['guitar', 'acoustic']


def lum(rgb):
    return 0.3 * rgb[0] + 0.59 * rgb[1] + 0.11 * rgb[2]


def nearest(rgb, pals):
    return min(pals, key=lambda k: sum((a - b) ** 2 for a, b in zip(pals[k]['script'], rgb)))


path = ROOT / 'mixes.json'
data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'mixes': []}
have = {m['name'] for m in data['mixes']}
by_base = {}
for m in data['mixes']:
    for t in m['set'].get('tags', []):
        if t in DARK_INKS or t in LIGHT_INKS:
            by_base.setdefault(m['base'], set()).add(t)

added = 0
for tj in sorted((ROOT / 'templates').glob('*/template.json')):
    base = tj.parent.name
    t = json.loads(tj.read_text(encoding='utf-8'))
    if not (tj.parent / t.get('background', 'background.mp4')).exists():
        continue
    tags = set(t.get('tags', []))
    ink = (t.get('ink_colors') or {}).get('script')
    party = t.get('category', 'marriage') != 'marriage'
    story = 'Story' in tags
    if story:  # stories are mostly light cards with maroon lettering; their gold night cards keep their gold
        pals, own = DARK_INKS, 'Maroon'
    elif not ink or lum(ink) > 140:  # gold or light lettering: a dark design
        pals, own = LIGHT_INKS, None
    elif 'Colourful' in tags:
        pals, own = {k: DARK_INKS[k] for k in COLOURFUL}, nearest(ink, DARK_INKS)
    else:
        pals, own = DARK_INKS, nearest(ink, DARK_INKS)
    rng = random.Random(base)
    done = by_base.get(base, set())
    for k, (pal, inks) in enumerate(pals.items()):
        if pal == own or pal in done:
            continue
        fset = rng.randrange(6)
        op = t.get('opening') or rng.choice(OPEN_P if party else OPEN_W)  # a design's own opening stays
        rev = rng.choice(['blur', 'swoosh'] if story else list(REVEALS))  # letters are slow on long stories
        name = f"mx_{base.replace('il_', '', 1)}_{pal.lower().replace(' ', '')}_{fset}{op[:2]}{rev[:2]}"
        if name in have:
            continue
        data['mixes'].append({
            'name': name, 'base': base, 'ink_everywhere': story,
            'set': {'title': f"{t['title']} {pal}",
                    'description': f"{t.get('description', '')} {pal} lettering, {REVEALS[rev]}.".strip(),
                    'ink_colors': inks, 'font_set': fset, 'opening': op, 'text_reveal': rev,
                    'music_id': t.get('music_id') if party else MUSIC[k % len(MUSIC)],
                    'order': t.get('order', 100) + 0.5 + k / 100,
                    'tags': sorted(tags | {pal})}})
        have.add(name)
        added += 1
path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
print('added', added, 'total', len(data['mixes']))
