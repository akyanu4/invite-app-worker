"""Designs with faces, from the painted pictures in worker/art/illustration_sources/faces (backgrounds made with
make_plate_bg.py into worker/templates/fc_*/background.mp4), plus the Night Walima painting.

Writes:
  - single designs: Rose Arch Couple, Chandelier Reception, Garden Couple, Family Portrait, Night Walima;
  - the Ivory Rose Story: the same couple on every card, the card-in-a-palace-hall opening, the couple's
    initials growing into their names, each function in its own colour (Haldi turmeric, Mehndi henna green,
    Nikah pearl, Walima midnight), and a dua card before the closing.

    python tools/make_face_story.py worker/templates
"""
import copy, json, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'worker/templates')
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

INK = {'script': [126, 30, 52], 'caps': [104, 74, 32], 'serif': [88, 58, 42], 'art': [150, 108, 40]}
INK_HALDI = {'script': [128, 34, 20], 'caps': [110, 58, 10], 'serif': [100, 50, 12], 'art': [128, 70, 10]}
INK_MEHNDI = {'script': [104, 22, 44], 'caps': [44, 64, 30], 'serif': [40, 56, 28], 'art': [120, 84, 24]}
INK_NIKAH = {'script': [112, 40, 64], 'caps': [96, 78, 52], 'serif': [80, 62, 48], 'art': [150, 112, 52]}
INK_WALIMA = {'script': [26, 38, 92], 'caps': [118, 86, 30], 'serif': [30, 42, 82], 'art': [150, 108, 40]}

# picture: (title, text_dy, max text width, about, tags)
FC = {
    'fc_nikah_arch': ('Rose Arch Couple', -420, 760,
                      'The bride and groom on ivory chairs under an arch of white roses and candles.', ['Nikah']),
    'fc_nikah_screen': ('Nikah with the Qazi', -430, 760,
                        'The groom and the bride on either side of a flower screen, the elder reading the nikah.',
                        ['Nikah']),
    'fc_reception_hall': ('Chandelier Reception', -470, 720,
                          'The groom in a black suit and the bride in a white gown under a crystal chandelier.',
                          ['Valima']),
    'fc_family': ('Family Portrait', -430, 760,
                  'The couple with both families and the little cousins among white roses.', ['Valima', 'Family']),
    'fc_vintage_garden': ('Garden Couple', -480, 720,
                          'The couple seated together in a rose garden arch, painted in soft vintage tones.',
                          ['Nikah']),
    'fc_dua': ('Dua Together', -450, 640, 'The couple with their hands raised in dua by a lattice window.', ['Nikah']),
    'il_night_walima': ('Night Walima', -110, 700,
                        'A navy night sky, a crescent moon, string lights and a glowing pavilion.', ['Valima', 'Dark']),
}
SINGLE = ['fc_nikah_arch', 'fc_reception_hall', 'fc_vintage_garden', 'fc_family', 'il_night_walima']
WASH = {'haldi': INK_HALDI, 'mehndi': INK_MEHNDI, 'nikah': INK_NIKAH, 'walima': INK_WALIMA}


def look(n, ink=None):
    _, dy, width, *_ = FC[n]
    return {'text_dy': dy, 'max_text_width': width,
            'ink_colors': ink or (None if n == 'il_night_walima' else INK)}  # gold on the night sky


def wash(fn):  # the function's colour at the edges of the card, under the words
    return {'type': 'image', 'src': f'washes/{fn}.png', 'size': 1920, 'x': 540, 'y': 960, 'in': 0, 'dur': 24,
            'reveal': 'blur', 'wash': True}


def card(n, bg_from=None, fn=None):
    d = {'background': f'../{n}/background.mp4', 'look': look(n, WASH.get(fn))}
    if bg_from is not None:
        d['bg_from'] = bg_from
    if fn:
        d['slots'] = [wash(fn)]
    return d


def couple_top(sc, grow=False):
    """The names in the open space at the top, above the painted couple; the initials can grow into the names."""
    pos = {'calligraphy/azwaja.png': (150, 70), '{groom_short}': (310, 150), '{couple_joiner}': (425, 76),
           '{bride_short}': (535, 130), '{couple_line}': (650, 30)}
    keep = []
    for x in sc['slots']:
        k = x.get('text', x.get('src'))
        if x.get('type') == 'divider':
            x['y'] = 220
            keep.append(x)
        elif k in pos:
            x['y'], x['size'] = pos[k]
            if grow and k in ('{groom_short}', '{bride_short}'):
                x['reveal'] = 'grow'
            keep.append(x)
    sc['slots'] = keep
    sc['look'] = {**sc.get('look', {}), 'text_dy': 0}


DUA = {'id': 'dua', 'start_frame': 0, 'end_frame': 270, 'bg_from': 300, 'transition_in': 'fade',
       'skip_if_empty': ['dua_text'],
       'slots': [{'type': 'art', 'src': 'calligraphy/allah_medallion.png', 'size': 170, 'max_width': 400, 'x': 540,
                  'y': 170, 'in': 6, 'dur': 30, 'reveal': 'blur'},
                 {'text': '{dua_title}', 'font': 'script', 'size': 96, 'max_width': 860, 'x': 540, 'y': 345,
                  'in': 20, 'dur': 26, 'reveal': 'blur'},
                 {'type': 'divider', 'width': 260, 'x': 540, 'y': 430, 'in': 28, 'dur': 20},
                 {'text': '{dua_text}', 'font': 'serif', 'size': 46, 'max_width': 820, 'x': 540, 'y': 580,
                  'in': 36, 'dur': 30, 'lines': 3, 'chars_per_line': 32}],
       'look': {'text_dy': 0, 'max_text_width': 640, 'ink_colors': INK},
       'background_override': '../fc_dua/background.mp4'}

# ---- single designs: the same painting on every card
for n in SINGLE:
    title, dy, width, about, tags = FC[n]
    t = copy.deepcopy(base)
    t.update(name=n, title=title, description=about, tags=tags + ['Illustrated'] + (['Faces'] if n[:3] == 'fc_' else []),
             music_id='guitar', category='marriage', order=-30 + SINGLE.index(n) * 0.1, text_dy=dy,
             max_text_width=width, background='background.mp4', ink_colors=look(n)['ink_colors'])
    if n[:3] == 'fc_':
        for sc in t['scenes']:
            if sc['id'] == 'couple':
                couple_top(sc)
        t['preview_scene'] = 'couple'
    (ROOT / n).mkdir(exist_ok=True)
    (ROOT / n / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')

# ---- Ivory Rose Story
story = copy.deepcopy(base)
per = {'bismillah': {'background': '../il_floral_arch/background.mp4', 'bg_from': 40,
                     'look': {'text_dy': 0, 'max_text_width': 720, 'ink_colors': INK}},
       'invite': {'background': '../il_ivory_frame/background.mp4', 'bg_from': 200,
                  'look': {'text_dy': 0, 'max_text_width': 640, 'ink_colors': INK}},
       'couple': card('fc_nikah_arch', 60), 'groom': card('fc_vintage_garden', 100),
       'bride': card('fc_nikah_screen', 200), 'save': card('fc_reception_hall', 300),
       'closing': card('fc_family', 500)}
scenes = []
for sc in story['scenes']:
    c = per.get(sc['id'])
    if c:
        sc['background_override'], sc['look'] = c['background'], c['look']
        if 'bg_from' in c:
            sc['bg_from'] = c['bg_from']
    if sc['id'] == 'couple':
        couple_top(sc, grow=True)
    if sc.get('repeat') == 'events':
        sc['event_backgrounds'] = {
            r'haldi|ubtan|manjha|manja': card('fc_vintage_garden', 300, 'haldi'),
            r'mehndi|mehendi|henna': card('fc_nikah_arch', 300, 'mehndi'),
            r'sangeet|sangit|dholki|dholak|geet': card('fc_family', 200, 'haldi'),
            r'baraat|barat|shaadi|shadi|wedding': card('fc_reception_hall', 100, 'nikah'),
            r'rukhsati|ruksati|rukhsat|vidaai|bidaai': {'background': '../il_rukhsati_doli/background.mp4',
                                                       'look': {'text_dy': -300, 'max_text_width': 760,
                                                                'ink_colors': INK_NIKAH},
                                                       'slots': [wash('nikah')]},
            r'nikah|nikkah|nikha|nikaah': card('fc_nikah_screen', None, 'nikah'),
            r'valima|walima|reception|dawat': card('fc_reception_hall', None, 'walima'),
        }
    if sc['id'] == 'closing':
        scenes.append(copy.deepcopy(DUA))
    scenes.append(sc)
story.update(name='fc_story_ivory', title='Ivory Rose Story', order=-25.8, scenes=scenes, music_id='guitar',
             category='marriage', background='../fc_nikah_arch/background.mp4', opening='hallcard',
             preview_scene='event', preview_events=['Nikah Ceremony', 'Mehndi', 'Haldi', 'Valima'],
             description='The same couple on every card, painted with their faces: the rose arch, the nikah with '
                         'the elder, the reception under the chandelier, a dua together and the whole family at '
                         'the end. Each function has its own colour and the initials grow into the names.',
             tags=['Nikah', 'Mehndi', 'Haldi', 'Valima', 'Illustrated', 'Story', 'Faces'])
(ROOT / 'fc_story_ivory').mkdir(exist_ok=True)
(ROOT / 'fc_story_ivory' / 'template.json').write_text(json.dumps(story, indent=2, ensure_ascii=False),
                                                       encoding='utf-8')

# ---- faceless versions: the same pictures redrawn without facial features, in worker/templates/nf_*/
def faceless(name, design):
    txt = json.dumps(design, indent=2, ensure_ascii=False).replace('../fc_', '../nf_')
    t = json.loads(txt)
    t['name'] = name
    t['title'] = design['title'] + ' (faceless)'
    t['tags'] = [x for x in design.get('tags', []) if x != 'Faces'] + ['Faceless']
    t['order'] = design.get('order', 0) + 0.05
    (ROOT / name).mkdir(exist_ok=True)
    (ROOT / name / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')


def have(n):
    return (ROOT / ('nf_' + n[3:]) / 'background.mp4').exists()


made = 0
for n in SINGLE:
    if n[:3] == 'fc_' and have(n):
        d = json.loads((ROOT / n / 'template.json').read_text(encoding='utf-8'))
        d['background'] = 'background.mp4'
        faceless('nf_' + n[3:], d)
        made += 1
STORY_PICS = ['fc_nikah_arch', 'fc_vintage_garden', 'fc_nikah_screen', 'fc_reception_hall', 'fc_family', 'fc_dua']
if all(have(n) for n in STORY_PICS):
    faceless('nf_story_ivory', story)
    made += 1
print('wrote', len(SINGLE) + 1, 'designs and', made, 'faceless ones')
