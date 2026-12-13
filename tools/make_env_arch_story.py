"""Royal Arch Envelope Story: the design on top of the env_arch_open / env_arch_text backgrounds (tools/make_env_arch.py).
The words are written in the sunset opening of the palace arch, in deep rose ink; the couple stays seated at the right."""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
lav = json.loads((ROOT / 'cs_lav_story' / 'template.json').read_text(encoding='utf-8'))
INK = {'script': [122, 38, 62], 'caps': [112, 52, 58], 'serif': [100, 46, 56], 'art': [150, 96, 70]}
OPEN, TEXT = '../env_arch_open/background.mp4', '../env_arch_text/background.mp4'
CX, Y0 = 540, 585
FS = {'groom': (0.8, 0.84), 'bride': (0.8, 0.84), 'event': (0.85, 0.88)}   # position and size factors, the rest 0.9/0.92
DELAY = {'bismillah': -31, 'couple': -165}          # the lavender timings carried a wait for its card to open
scenes = []
for sc in copy.deepcopy(lav['scenes']):
    sid = sc['id']
    first = sid == 'bismillah'
    sc['background_override'] = OPEN if first else TEXT
    sc['start_frame'], sc['end_frame'] = (0, 470) if first else (0, 400)
    sc.pop('bg_from', None)
    sc['fit_box'] = [570, 1250]
    sc['look'] = {'text_dy': 0, 'max_text_width': 560, 'ink_colors': INK}
    d = DELAY.get(sid, 0)
    F, SF = FS.get(sid, (0.9, 0.92))
    for x in sc['slots']:
        x['x'] = CX
        x['y'] = round(Y0 + (x['y'] - 560) * F)
        if 'size' in x:
            x['size'] = round(x['size'] * SF)
        if 'width' in x:
            x['width'] = round(x['width'] * SF)
        if x.get('text') in ('{groom_father}', '{bride_father}'):
            x['size'] = 54
        if x.get('text') in ('{groom_relation}', '{bride_relation}', '{groom_parents_label}', '{bride_parents_label}'):
            x['size'] = 46
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], 560)
        if 'in' in x:
            x['in'] += d
    scenes.append(sc)
tpl = {k: v for k, v in lav.items() if k != 'scenes'}
tpl.update(name='env_arch_story', title='Royal Arch Envelope Story', order=-32.0, ink_colors=INK, background=OPEN, scenes=scenes,
           description='A blush envelope with a wax seal opens onto a royal palace arch at sunset, the couple seated beside it; '
                       'the names, the date and the places are written in the glowing opening of the arch.')
tpl['tags'] = ['Nikah', 'Valima', 'Royal', 'Floral', 'Animated', 'Story']
out = ROOT / 'env_arch_story'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', out / 'template.json')
