"""Birthday designs painted in Google Flow / Gemini (backgrounds: tools/make_birthday_clips.py).

Uses Confetti Night's four cards (intro, family, event, close) and lets the worker fit the words into the calm part
of each painting (fit_box = [top, bottom] in pixels, max_text_width = width).

    python tools/make_birthday_designs.py
"""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'birthday_confetti' / 'template.json').read_text(encoding='utf-8'))

ROSE = {'script': [176, 70, 100], 'caps': [112, 78, 58], 'serif': [104, 76, 60], 'art': [190, 140, 70]}
PEONY = {'script': [150, 64, 92], 'caps': [118, 74, 62], 'serif': [108, 72, 64], 'art': [176, 130, 70]}
LIGHT = {'script': [250, 236, 200], 'caps': [244, 232, 206], 'serif': [244, 232, 206], 'art': [236, 188, 96]}
GOLD = {'script': [238, 204, 130], 'caps': [232, 196, 120], 'serif': [240, 228, 198], 'art': [232, 196, 120]}

# name: (title, about, tags, fonts, ink, fit_box, width, music)
D = {
    'bd_animals': ('Storybook Animals Party', 'Painted baby elephant, giraffe and bunny with balloons and a birthday cake; they bob and wave on warm paper.',
                   ['Kids', 'Light', 'Painted', 'Animated'],
                   {'script': 'KaushanScript-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'Playfair-VF.ttf'},
                   ROSE, (850, 1500), 560, 'festive'),
    'bd_peony': ('Blush Peony Milestone', 'Watercolour peonies, roses and a silk bow frame blush paper while butterflies drift and petals fall.',
                 ['Adults', 'Light', 'Floral', 'Painted', 'Animated'],
                 {'script': 'PinyonScript-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'Playfair-VF.ttf'},
                 PEONY, (560, 1300), 520, 'festive'),
    'bd_blackgold': ('Black & Gold Milestone', 'A gold-leaf art-deco frame on black with rising champagne bubbles, glitter and a sweep of light.',
                     ['Adults', 'Dark', 'Gold', 'Animated'],
                     {'script': 'GreatVibes-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'},
                     GOLD, (600, 1480), 600, 'festive'),
    'bd_sports': ('Sports Stadium Birthday', 'A cartoon footballer dribbles under floodlights at dusk, with sparks rising and a fast stadium beat.',
                  ['Kids', 'Dark', 'Sports', 'Animated'],
                  {'script': 'Oswald-VF.ttf', 'caps': 'Oswald-VF.ttf', 'serif': 'Oswald-VF.ttf'},
                  LIGHT, (230, 1020), 860, 'sports'),
}

for i, (name, (title, about, tags, fonts, ink, box, width, music)) in enumerate(D.items()):
    scenes = []
    for sc in copy.deepcopy(base['scenes']):
        sc.update(auto_place=False, fit_box=list(box), fit_all=True, sized_for_phone=True,
                  look={'text_dy': 0, 'max_text_width': width, 'ink_colors': ink})
        scenes.append(sc)
    tpl = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
    tpl.update(name=name, title=title, description=about, tags=tags, order=-20.0 + i, category='birthday', fonts=fonts,
               ink_colors=ink, music_id=music, animated=True, opening='none', scenes=scenes)
    if name == 'bd_sports':
        tpl['font_set'] = dict(fonts)  # also honoured while a design waits for its review
        tpl['lettering'] = 'own'  # keeps its condensed sports lettering (Oswald) instead of a style set
    out = ROOT / name
    (out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
    print('wrote', out / 'template.json')
