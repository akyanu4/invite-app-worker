"""Makes many designs by mixing: each base design (its painting and layout) gets other ink colours, lettering,
an opening, an animation and music. The mixes are written to worker/mixes.json; the worker treats each one as a
design of its own (with its own style number), but they all share the base's background video.

    python tools/make_mixes.py [per_base=4]

Re-running keeps existing mixes (same names, so their style numbers never change) and adds new ones up to
per_base for every base.
"""
import itertools, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker'
PER = int(sys.argv[1]) if len(sys.argv) > 1 else 4

# light paintings, lettering in ink (the dark-gold designs keep their own look)
BASES = ['il_floral_arch', 'il_mughal_courtyard', 'il_moonlit_arch', 'il_rose_courtyard', 'il_ivory_frame',
         'il_blush_florals', 'il_royal_doors', 'il_couple_chairs', 'il_nikah_family', 'il_mehndi_sofa',
         'il_reception_suit', 'il_dholak_geet', 'il_haldi_family', 'bw_blue_roses', 'bw_blue_arch',
         'bw_blue_jharokha']
PALETTES = {  # script, caps, serif, art  (RGB)
    'Maroon': {'script': [126, 30, 52], 'caps': [104, 74, 32], 'serif': [88, 58, 42], 'art': [150, 108, 40]},
    'Emerald': {'script': [16, 96, 72], 'caps': [28, 72, 54], 'serif': [36, 66, 54], 'art': [50, 110, 70]},
    'Navy': {'script': [26, 50, 110], 'caps': [30, 44, 80], 'serif': [40, 52, 80], 'art': [40, 70, 130]},
    'Plum': {'script': [100, 32, 96], 'caps': [84, 44, 78], 'serif': [74, 46, 70], 'art': [120, 60, 110]},
    'Copper': {'script': [150, 72, 44], 'caps': [118, 70, 40], 'serif': [96, 62, 44], 'art': [160, 100, 50]},
    'Teal': {'script': [22, 104, 140], 'caps': [28, 52, 96], 'serif': [34, 70, 110], 'art': [28, 84, 128]},
}
OPENINGS = ['envelope', 'curtain', 'shutters', 'scroll', 'jaali', 'petals', 'lanterns', 'golddust']
REVEALS = {'blur': 'soft focus', 'swoosh': 'gliding lines', 'letters': 'letter by letter'}
MUSIC = ['guitar', 'acoustic']

path = ROOT / 'mixes.json'
data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'mixes': []}
have = {m['name'] for m in data['mixes']}
for b, base in enumerate(BASES):
    tdir = ROOT / 'templates' / base
    if not (tdir / 'template.json').exists():
        continue
    t = json.loads((tdir / 'template.json').read_text(encoding='utf-8'))
    own = 'Teal' if base.startswith('bw_') else 'Maroon'  # skip the colour the base already has
    rng = random.Random(base)
    combos = [c for c in itertools.product(PALETTES, range(6), OPENINGS, REVEALS) if c[0] != own]
    rng.shuffle(combos)
    used_pal = set()
    made = sum(1 for m in data['mixes'] if m['base'] == base)
    for pal, fset, op, rev in combos:
        if made >= PER:
            break
        if pal in used_pal and len(used_pal) < len(PALETTES) - 1:
            continue  # spread the colours first
        name = f"mx_{base.split('_', 1)[1]}_{pal.lower()}_{fset}{op[:2]}{rev[:2]}"
        if name in have:
            continue
        used_pal.add(pal)
        data['mixes'].append({
            'name': name, 'base': base,
            'set': {'title': f"{t['title']} {pal}",
                    'description': f"{t.get('description', '')} {pal} lettering, {REVEALS[rev]}.".strip(),
                    'ink_colors': PALETTES[pal], 'font_set': fset, 'opening': op, 'text_reveal': rev,
                    'music_id': MUSIC[(b + made) % len(MUSIC)], 'order': t.get('order', 100) + 0.5 + made / 100,
                    'tags': sorted(set(t.get('tags', [])) | {pal})}})
        have.add(name)
        made += 1
path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
print('mixes:', len(data['mixes']))
