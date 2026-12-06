"""Blue watercolour designs: navy and sky-blue roses on pale blue washes, teal script with condensed capitals,
lines that glide in. Built from the blush/arch/jharokha designs' layouts.

    python tools/make_blue_templates.py
"""
import json
from pathlib import Path

# the rose corners pop up on every card of the Blue Roses page (tools/make_flower_pop.py made them)
POPS = [{'type': 'image', 'src': 'illustrations/blue_roses_pop_0.png', 'size': 741, 'x': 383, 'y': 370,
         'pop': [0.0, 0.0], 'in': 0, 'dur': 20, 'pop_frames': 26},
        {'type': 'image', 'src': 'illustrations/blue_roses_pop_1.png', 'size': 1028, 'x': 649, 'y': 1406,
         'pop': [1.0, 1.0], 'in': 6, 'dur': 20, 'pop_frames': 30}]

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
PICS = {'groom': {'type': 'image', 'src': 'illustrations/groom_sehra.png', 'size': 640, 'x': 540, 'y': 470,
                  'in': 0, 'dur': 30, 'reveal': 'ink'},
        'bride': {'type': 'image', 'src': 'illustrations/bride_mehndi.png', 'size': 640, 'x': 540, 'y': 470,
                  'in': 0, 'dur': 30, 'reveal': 'ink'}}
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
             text_reveal='letters', text_dy=dy, max_text_width=mw, font_set=FONTS, opening='bluepetals')
    for sc in t['scenes']:
        sc.pop('look', None)
        sc.pop('background_override', None)
        sc.pop('event_backgrounds', None)
        if name == 'bw_blue_roses':
            sc['slots'] = POPS + sc['slots']
            # the words keep to the calm middle between the two rose corners
            box = {'groom': [480, 1110], 'bride': [480, 1110], 'couple': [520, 1200],
                   'bismillah': [520, 1200], 'closing': [520, 1160]}.get(sc['id'], [610, 1120])
            sc.update(fit_box=box, fit_all=True, auto_place=False)
            for x in sc['slots']:  # long lines wrap rather than reach the roses at the sides
                if x.get('text') in ('{bismillah_line2}', '{closing_line}'):
                    x['max_width'] = 520
                    x['size'] = max(x.get('size', 0), 58)
                if x.get('text') == '{compliments}':
                    x['max_width'] = 560
        if sc['id'] in PICS:  # the groom's sehra and the bride's mehndi hands, painted in watercolour
            sc['slots'] = sc['slots'] + [PICS[sc['id']]]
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
        sc['slots'] = [x for x in sc['slots'] if not x.get('pop')]  # the arch and jharokha keep their flowers
        for k in ('fit_box', 'fit_all', 'auto_place'):  # their own frames place the words
            sc.pop(k, None)
        n = per[sc['id']]
        sc['background_override'] = f'../{n}/background.mp4'
        sc['look'] = look[n]
    if sc.get('repeat') == 'events':
        sc['event_backgrounds'] = {r'nikah|nikkah|nikha|nikaah': {'background': '../bw_blue_arch/background.mp4',
                                                                   'look': look['bw_blue_arch'], 'no_pop': True},
                                   r'valima|walima|reception|dawat': {'background': '../bw_blue_jharokha/background.mp4',
                                                                      'look': look['bw_blue_jharokha'], 'no_pop': True}}
t['background'] = '../bw_blue_roses/background.mp4'
(ROOT / 'bw_blue_story').mkdir(exist_ok=True)
(ROOT / 'bw_blue_story' / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote 4 blue designs')
