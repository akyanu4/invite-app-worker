"""Writes template.json for the illustrated designs (backgrounds made by make_plate_bg.py / make_doors_bg.py).
Copies Ivory Jharokha's layout (Bismillah ... closing, blur reveals) and sets each painting's text area.

  python tools/make_illustrated_templates.py worker/templates
"""
import copy, json, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'worker/templates')
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

INK = {'script': [126, 30, 52], 'caps': [104, 74, 32], 'serif': [88, 58, 42], 'art': [150, 108, 40]}
INK_MEHNDI = {'script': [104, 22, 44], 'caps': [44, 64, 30], 'serif': [40, 56, 28], 'art': [120, 84, 24]}
INK_MANJHA = {'script': [128, 34, 20], 'caps': [110, 58, 10], 'serif': [100, 50, 12], 'art': [128, 70, 10]}
GOLD = None

# name: (title, painting's free area as text_dy / max width, ink, couple picture + top of the names, music, tags, about)
D = {
    'il_floral_arch': ('Floral Arch', 0, 720, INK, None, 'romantic', ['Nikah', 'Light'],
                       'Painted ivory arch with gold vines, roses and glowing lanterns.'),
    'il_mughal_courtyard': ('Mughal Courtyard', 165, 700, INK, ('couple_nikah', 690), 'romantic', ['Nikah', 'Light'],
                            'A marble courtyard under a crescent moon, with the couple in ivory and gold.'),
    'il_moonlit_arch': ('Moonlit Arch', 100, 700, INK, ('couple_nikah', 660), 'romantic', ['Nikah', 'Light'],
                        'Lanterns and white roses frame a moonlit mosque view.'),
    'il_rose_courtyard': ('Rose Courtyard', 80, 700, INK, ('couple_valima', 640), 'royal', ['Nikah', 'Valima', 'Light'],
                          'Painted rose vines, lanterns and a marble courtyard, with the couple in mint and black.'),
    'il_ivory_frame': ('Ivory Frame', 0, 640, INK, None, 'romantic', ['Nikah', 'Valima', 'Light'],
                       'A painted Mughal frame with blush roses.'),
    'il_blush_florals': ('Blush Florals', 40, 620, INK, None, 'romantic', ['Light', 'Floral'],
                         'Watercolour peonies and roses on soft ivory with gold sparkles.'),
    'il_mehndi_canopy': ('Mehndi Canopy', -40, 640, INK_MEHNDI, None, 'festive', ['Mehndi', 'Colourful'],
                         'Green drapes, marigold and motia garlands and floor cushions.'),
    'il_manjha_drapes': ('Manjha Drapes', 0, 600, INK_MANJHA, None, 'festive', ['Haldi', 'Colourful'],
                         'Yellow drapes, marigold strings and brass urns for Manjha or Ubtan.'),
    'il_baraat_entrance': ('Baraat Entrance', -60, 560, GOLD, ('couple_red', 300), 'festive', ['Baraat', 'Dark'],
                           'A flower arch, lanterns and a red carpet, with the couple in red and ivory.'),
    'il_valima_hall': ('Valima Hall', -30, 520, INK, ('couple_valima', 400), 'royal', ['Valima'],
                       'Chandeliers, maroon drapes and a floral stage.'),
    'il_dholki_night': ('Dholki Night', -100, 640, GOLD, None, 'festive', ['Sangeet', 'Dark'],
                        'Plum velvet, fairy lights, lanterns and a dholak on cushions.'),
    'il_rukhsati_doli': ('Rukhsati Doli', -300, 760, INK, None, 'romantic', ['Rukhsati', 'Light'],
                         'A flower-decked doli at dawn with petals in the air.'),
    'il_royal_doors': ('Royal Doors', 0, 640, INK, None, 'romantic', ['Nikah', 'Light'],
                       'Carved golden doors open and the camera moves through into a marble garden.'),
}


def look(name):
    t = D[name]
    return {'text_dy': t[1], 'max_text_width': t[2], 'ink_colors': t[3]}


def couple_scene(sc, pic, top):
    """Names in the upper part, the couple illustration standing below them."""
    s = copy.deepcopy(sc)
    by = {x.get('text', x.get('src')): x for x in s['slots']}
    pos = {'calligraphy/azwaja.png': (top, 60), '{couple_title}': (top + 85, 36), '{groom_short}': (top + 200, 140),
           '{couple_joiner}': (top + 300, 68), '{bride_short}': (top + 395, 118), '{couple_line}': (top + 480, 28)}
    keep = []
    for x in s['slots']:
        k = x.get('text', x.get('src'))
        if x.get('type') == 'divider':
            x['y'] = top + 130
            keep.append(x)
        elif k in pos:
            x['y'], x['size'] = pos[k]
            keep.append(x)
    height = 1900 - (top + 530)
    keep.append({'type': 'image', 'src': f'illustrations/{pic}.png', 'size': height, 'x': 540,
                 'y': 1900 - height // 2, 'in': 2, 'dur': 30, 'reveal': 'blur'})
    s['slots'] = keep
    s['look'] = {'text_dy': 0}
    return s


for name, (title, dy, width, ink, couple, music, tags, about) in D.items():
    t = copy.deepcopy(base)
    t.update(name=name, title=title, description=about, tags=tags + ['Illustrated'], music_id=music,
             category='marriage', order=-20 + list(D).index(name), text_dy=dy, max_text_width=width,
             background='background.mp4')
    t['ink_colors'] = ink
    if couple:
        t['scenes'] = [couple_scene(s, *couple) if s['id'] == 'couple' else s for s in t['scenes']]
        t['preview_scene'] = 'couple'
    if name == 'il_royal_doors':  # doors open during the Bismillah card; everything else after frame 210
        for s in t['scenes']:
            if s['id'] == 'bismillah':
                s['bg_from'], s['end_frame'] = 0, 330
                for x in s['slots']:
                    x['in'] += 210
            else:
                s['bg_from'] = s.get('bg_from', s['start_frame']) + 210
    out = ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    (out / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')

# Illustrated Wedding Story: a painting for every card, so the video tells the whole story
story = json.loads((ROOT / 'il_mughal_courtyard' / 'template.json').read_text(encoding='utf-8'))
story.update(name='il_wedding_story', title='Illustrated Wedding Story', order=-21,
             description='The whole story in paintings: a different scene for every card, the doors open to welcome '
                         'guests, and the doli curtains blow at the Rukhsati and the couple walks in at the Baraat, Valima and closing.',
             tags=['Nikah', 'Mehndi', 'Haldi', 'Sangeet', 'Baraat', 'Valima', 'Rukhsati', 'Illustrated', 'Story'],
             background='../il_mughal_courtyard/background.mp4', music_id='royal', preview_scene='event',
             preview_events=['Mehndi', 'Manjha', 'Dholki Night', 'Nikah Ceremony', 'Baraat', 'Valima Reception'])


def walking(pic, height, from_x, to_x=540, at=40):
    return {'type': 'image', 'src': f'illustrations/{pic}.png', 'size': height, 'x': to_x, 'y': 1900 - height // 2,
            'in': at, 'dur': 20, 'walk_from_x': from_x, 'walk_frames': 150}


def walking_clip(height, at=30):  # the couple really walking towards us, in an arched doorway
    return {'type': 'clip', 'src': 'clips/couple_walk.webm', 'size': height, 'x': 540,
            'y': 1930 - height // 2, 'in': at}


def card(n, bg_from=None, slots=None):
    d = {'background': f'../{n}/background.mp4', 'look': look(n)}
    if bg_from is not None:
        d['bg_from'] = bg_from
    if slots:
        d['slots'] = slots
    return d


# which painting each card uses (the couple card keeps the courtyard with the couple standing)
per_card = {
    'bismillah': card('il_floral_arch', 40),
    'invite': card('il_royal_doors', 0),
    'groom': card('il_moonlit_arch', 300),
    'bride': card('il_rose_courtyard', 500),
    'save': card('il_blush_florals', 700),
    'closing': card('il_mughal_courtyard', 900, [walking_clip(640, 30)]),
}
for sc in story['scenes']:
    c = per_card.get(sc['id'])
    if c:
        sc['background_override'] = c['background']
        sc['look'] = c['look']
        sc['bg_from'] = c['bg_from']
        sc['slots'] = sc['slots'] + c.get('slots', [])
    if sc['id'] == 'invite':  # the doors open first, then the words appear
        sc['end_frame'] = 330
        for x in sc['slots']:
            x['in'] += 215
ev = {
    r'mehndi|mehendi|henna': card('il_mehndi_canopy'),
    r'haldi|ubtan|manjha|manja': card('il_manjha_drapes'),
    r'sangeet|sangit|dholki': card('il_dholki_night'),
    r'baraat|barat|shaadi|shadi|wedding': card('il_baraat_entrance', None, [walking('couple_red', 640, -420, 540, 60)]),
    r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card('il_rukhsati_doli'),
    r'valima|walima|reception|dawat': card('il_valima_hall', None, [walking_clip(620, 50)]),
    r'nikah|nikkah|nikha|nikaah': card('il_mughal_courtyard'),
}
for s_ in story['scenes']:
    if s_.get('repeat') == 'events':
        s_['event_backgrounds'] = ev
out = ROOT / 'il_wedding_story'
out.mkdir(parents=True, exist_ok=True)
(out / 'template.json').write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', len(D) + 1, 'designs')
