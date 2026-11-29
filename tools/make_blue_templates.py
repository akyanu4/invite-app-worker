"""Blue watercolour designs: navy and sky-blue roses on pale blue washes, teal script with condensed capitals,
lines that glide in. Built from the blush/arch/jharokha designs' layouts.

    python tools/make_blue_templates.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
INK = {'script': [22, 104, 140], 'caps': [28, 52, 96], 'serif': [34, 70, 110], 'art': [28, 84, 128]}
FONTS = {'script': 'GreatVibes-Regular.ttf', 'caps': 'Oswald-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'}
D = {  # name: (title, layout from, text_dy, width, description)
    'bw_blue_roses': ('Blue Roses', 'il_blush_florals', 40, 620,
                      'Navy and white roses on a soft blue watercolour wash; lines glide in.'),
    'bw_blue_arch': ('Blue Floral Arch', 'il_floral_arch', 0, 700,
                     'A silver Mughal arch with blue roses and lanterns on blue watercolour.'),
    'bw_blue_jharokha': ('Blue Jharokha', 'il_ivory_frame', 0, 640,
                         'A carved jharokha frame with blue and white roses on pale blue.'),
}
for i, (name, (title, base, dy, mw, about)) in enumerate(D.items()):
    t = json.loads((ROOT / base / 'template.json').read_text(encoding='utf-8'))
    t.update(name=name, title=title, description=about, order=-14 + i * 0.1, background='background.mp4',
             tags=['Light', 'Floral', 'Blue', 'Illustrated'], music_id='guitar', ink_colors=INK,
             text_reveal='swoosh', text_dy=dy, max_text_width=mw, font_set=FONTS, opening='bluepetals')
    for sc in t['scenes']:
        sc.pop('look', None)
        sc.pop('background_override', None)
        sc.pop('event_backgrounds', None)
    (ROOT / name).mkdir(exist_ok=True)
    (ROOT / name / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')

# Blue story: the three blue pages through the invitation
t = json.loads((ROOT / 'bw_blue_roses' / 'template.json').read_text(encoding='utf-8'))
t.update(name='bw_blue_story', title='Blue Watercolour Story', order=-13.5,
         description='Blue roses all the way: the arch, the jharokha and the rose pages take turns through the cards.',
         tags=['Light', 'Floral', 'Blue', 'Story', 'Illustrated'], preview_scene='event',
         preview_events=['Nikah Ceremony', 'Valima Reception', 'Mehndi'])
look = {'bw_blue_arch': {'text_dy': 0, 'max_text_width': 700, 'ink_colors': INK},
        'bw_blue_jharokha': {'text_dy': 0, 'max_text_width': 640, 'ink_colors': INK}}
per = {'bismillah': 'bw_blue_arch', 'groom': 'bw_blue_jharokha', 'bride': 'bw_blue_arch', 'closing': 'bw_blue_arch'}
for sc in t['scenes']:
    if sc['id'] in per:
        n = per[sc['id']]
        sc['background_override'] = f'../{n}/background.mp4'
        sc['look'] = look[n]
    if sc.get('repeat') == 'events':
        sc['event_backgrounds'] = {r'nikah|nikkah|nikha|nikaah': {'background': '../bw_blue_arch/background.mp4',
                                                                   'look': look['bw_blue_arch']},
                                   r'valima|walima|reception|dawat': {'background': '../bw_blue_jharokha/background.mp4',
                                                                      'look': look['bw_blue_jharokha']}}
t['background'] = '../bw_blue_roses/background.mp4'
(ROOT / 'bw_blue_story').mkdir(exist_ok=True)
(ROOT / 'bw_blue_story' / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote 4 blue designs')
