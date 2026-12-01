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
INK_SAGE = {'script': [92, 82, 40], 'caps': [112, 92, 44], 'serif': [76, 72, 46], 'art': [150, 120, 56]}  # olive and gold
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
                         'Emerald Mughal drapes with white motia (jasmine) strings and floor cushions.'),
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
    'il_nikah_family': ('Nikah with Family', -520, 760, INK, None, 'romantic', ['Nikah', 'Light', 'Family'],
                        'The groom with his father and uncles on the nikah mattress under jasmine garlands.'),
    'il_couple_chairs': ('Couple on Stage', -520, 760, INK, None, 'royal', ['Valima', 'Light', 'Family'],
                         'The couple seated on carved gold chairs before a wall of roses and chandeliers.'),
    'il_mehndi_sofa': ('Mehndi Sofa', -380, 640, INK, None, 'festive', ['Mehndi', 'Light', 'Family'],
                       'The couple together on a cream and gold sofa with lanterns and jasmine strings.'),
    'il_haldi_family': ('Haldi with Family', -420, 760, INK_MANJHA, None, 'festive', ['Haldi', 'Colourful', 'Family'],
                        'The bride in yellow with her aunties and cousins applying haldi.'),
    'il_reception_suit': ('Reception Evening', -420, 760, INK, None, 'guitar', ['Valima', 'Light', 'Family'],
                          'The groom in a navy suit and the bride in blush under fairy lights.'),
    'il_royal_doors': ('Royal Doors', 0, 640, INK, None, 'romantic', ['Nikah', 'Light'],
                       'Carved golden doors open and the camera moves through into a marble garden.'),
    'il_baraat_dance': ('Baraat Dance', -470, 760, GOLD, None, 'festive', ['Baraat', 'Dark'],
                        'The groom on a white horse with the dhol and the baraat dancing through a lit street.'),
    'il_baraat_fireworks': ('Baraat Fireworks', -540, 760, GOLD, None, 'festive', ['Baraat', 'Dark'],
                            'Fireworks over a flower-lit venue gate and guests with sparklers.'),
    'il_dholak_geet': ('Dholak Geet', -460, 760, INK, None, 'festive', ['Sangeet', 'Light', 'Family'],
                       'Women singing with the dholak around the bride, under lanterns and fairy lights.'),
    'il_sage_arch': ('Sage Rose Arch', 0, 620, INK_SAGE, ('sage_reception', 640), 'guitar', ['Nikah', 'Light'],
                     'An ivory arch of white roses on sage green, with gold lattice and the couple in ivory.'),
}


# the soft acoustic and acoustic guitar tracks are the default for every marriage design (the older synth
# tracks stay in the list for anyone who picks them)
BETTER_MUSIC = {'romantic': 'guitar', 'royal': 'guitar', 'festive': 'guitar', 'party': 'guitar', 'acoustic': 'guitar'}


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
    height = int((1900 - (top + 530)) * 0.9)  # a little shorter, leaving room for the bigger names
    keep.append({'type': 'image', 'src': f'illustrations/{pic}.png', 'size': height, 'x': 540,
                 'y': 1900 - height // 2, 'in': 2, 'dur': 30, 'reveal': 'blur'})
    s['slots'] = keep
    s['look'] = {'text_dy': 0}
    return s


for name, (title, dy, width, ink, couple, music, tags, about) in D.items():
    t = copy.deepcopy(base)
    music = BETTER_MUSIC.get(music, music)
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

def walking(pic, height, from_x, to_x=540, at=40):
    return {'type': 'image', 'src': f'illustrations/{pic}.png', 'size': height, 'x': to_x, 'y': 1900 - height // 2,
            'in': at, 'dur': 20, 'walk_from_x': from_x, 'walk_frames': 150}


def walking_clip(height, at=30):  # the couple really walking towards us, in an arched doorway
    return {'type': 'clip', 'src': 'clips/couple_walk.webm', 'size': height, 'x': 540,
            'y': 1930 - height // 2, 'in': at}


PEOPLE_SCALE, PEOPLE_LIFT = 1.2, 70  # people at the foot of a card drawn a fifth bigger, the words lifted to match


def card(n, bg_from=None, slots=None, dy=None):
    d = {'background': f'../{n}/background.mp4', 'look': look(n)}
    if dy is not None:  # text moved up to leave room for people standing at the bottom
        lift = PEOPLE_LIFT if any(s.get('type') == 'image' for s in slots or []) else 0
        d['look']['text_dy'] = dy - lift
    if bg_from is not None:
        d['bg_from'] = bg_from
    if slots:
        d['slots'] = slots
    return d


def standing(pic, height):  # a cut-out group standing at the bottom of the card
    height = int(height * PEOPLE_SCALE)
    return {'type': 'image', 'src': f'illustrations/{pic}.png', 'size': height, 'x': 540,
            'y': 1920 - height // 2, 'in': 4, 'dur': 30, 'reveal': 'blur'}


def events(nikah='il_mughal_courtyard', valima=None, baraat=None, first=None):
    d = {
        r'mehndi|mehendi|henna': card('il_mehndi_canopy'),
        r'haldi|ubtan|manjha|manja': card('il_manjha_drapes'),
        r'sangeet|sangit|dholki|dholak|geet': card('il_dholak_geet'),
        r'baraat|barat|shaadi|shadi|wedding': baraat or card('il_baraat_dance'),
        r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card('il_rukhsati_doli'),
        r'valima|walima|reception|dawat': valima or card('il_valima_hall', None, [walking_clip(620, 50)]),
        r'nikah|nikkah|nikha|nikaah': card(nikah),
    }
    first = first or {}  # scenes chosen for this story are matched before the usual ones
    return {**first, **{k: v for k, v in d.items() if k not in first}}


EVENTS_SHOWN = ['Mehndi', 'Manjha', 'Dholki Night', 'Nikah Ceremony', 'Baraat', 'Valima Reception']
STORY_TAGS = ['Nikah', 'Mehndi', 'Haldi', 'Sangeet', 'Baraat', 'Valima', 'Rukhsati', 'Illustrated', 'Story']


def make_story(name, title, order, couple_design, music, about, per_card, ev, preview=None):
    """A story design: a different painting for every card and every event, so the video tells the whole story.
    The couple card keeps couple_design's painting with its couple standing."""
    story = json.loads((ROOT / couple_design / 'template.json').read_text(encoding='utf-8'))
    story.update(name=name, title=title, order=order, description=about, tags=STORY_TAGS,
                 background=f'../{couple_design}/background.mp4', music_id=music, preview_scene='event',
                 preview_events=preview or EVENTS_SHOWN)  # the first event is the design's picture in the list
    for sc in story['scenes']:
        c = per_card.get(sc['id'])
        if c:
            sc['background_override'] = c['background']
            sc['look'] = c['look']
            if 'bg_from' in c:
                sc['bg_from'] = c['bg_from']
            sc['slots'] = sc['slots'] + c.get('slots', [])
            if 'il_royal_doors' in c['background'] and c.get('bg_from', 0) < 200:
                sc['end_frame'] = max(sc['end_frame'], sc['start_frame'] + 330)  # doors open, then the words
                for x in sc['slots']:
                    x['in'] += 215
        if sc.get('repeat') == 'events':
            sc['event_backgrounds'] = ev
    out = ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    (out / 'template.json').write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding='utf-8')


# 1. Illustrated Wedding Story: palace doors, mosque arch, rose courtyard, the couple walks out at the end
make_story('il_wedding_story', 'Illustrated Wedding Story', -21, 'il_mughal_courtyard', 'guitar',
           'The whole story in paintings: a different scene for every card, the doors open to welcome guests, '
           'and the doli curtains blow at the Rukhsati and the couple walks in at the Baraat, Valima and closing.',
           {'bismillah': card('il_floral_arch', 40), 'invite': card('il_royal_doors', 0),
            'groom': card('il_moonlit_arch', 300), 'bride': card('il_rose_courtyard', 500),
            'save': card('il_blush_florals', 700),
            'closing': card('il_mughal_courtyard', 900, [walking_clip(640, 30)])},
           events(),
           preview=['Nikah Ceremony', 'Mehndi', 'Baraat', 'Rukhsati', 'Valima Reception'])

# 2. Garden Story: soft roses and florals all the way, couple in mint and black
make_story('il_story_garden', 'Rose Garden Story', -22, 'il_rose_courtyard', 'guitar',
           'A soft garden story: ivory frames, roses and blush florals on every card, a painting for each event, '
           'and the couple walks out of a doorway at the end.',
           {'bismillah': card('il_ivory_frame', 60), 'invite': card('il_floral_arch', 200),
            'groom': card('il_moonlit_arch', 400), 'bride': card('il_blush_florals', 300),
            'save': card('il_ivory_frame', 600),
            'closing': card('il_floral_arch', 800, [walking_clip(600, 30)])},
           events(nikah='il_moonlit_arch'),
           preview=['Rukhsati', 'Nikah Ceremony', 'Mehndi', 'Valima Reception'])

# 3. Moonlit Night Story: lanterns and the mosque under the moon, palace doors, couple in ivory
make_story('il_story_moonlit', 'Moonlit Night Story', -23, 'il_moonlit_arch', 'guitar',
           'Lanterns, a crescent moon and palace doors: an evening story with a painting for every card and event.',
           {'bismillah': card('il_moonlit_arch', 60), 'invite': card('il_royal_doors', 0),
            'groom': card('il_mughal_courtyard', 300), 'bride': card('il_ivory_frame', 500),
            'save': card('il_floral_arch', 700),
            'closing': card('il_mughal_courtyard', 900, [walking_clip(640, 30)])},
           events(nikah='il_moonlit_arch',  # the Walima under the night sky (tools/make_night_walima.py)
                  valima={'background': '../il_night_walima/background.mp4',
                          'look': {'text_dy': -110, 'max_text_width': 600, 'ink_colors': None},
                          'fit_box': [130, 890]}),  # the open sky above the domes and light strings
           preview=['Nikah Ceremony', 'Valima Reception', 'Baraat', 'Rukhsati'])
_t = json.loads((ROOT / 'il_story_moonlit' / 'template.json').read_text(encoding='utf-8'))
_t['opening'] = 'bismillah'  # gold Bismillah written on emerald, then the initials
(ROOT / 'il_story_moonlit' / 'template.json').write_text(json.dumps(_t, indent=2, ensure_ascii=False), encoding='utf-8')

# 4. Baraat Story: dancing with the dhol, the groom on his horse, fireworks and sparklers
make_story('il_story_baraat', 'Baraat Celebration Story', -24, 'il_baraat_entrance', 'guitar',
           'A festive story led by the Baraat: the couple in red on the red carpet, the groom on his horse with the '
           'dhol and dancers, fireworks over the gate, and a painting for every event from Mehndi to Valima.',
           {'bismillah': card('il_floral_arch', 60), 'invite': card('il_royal_doors', 0),
            'groom': card('il_baraat_dance', 200), 'bride': card('il_rose_courtyard', 500),
            'save': card('il_baraat_fireworks', 300),
            'closing': card('il_baraat_fireworks', 700, [standing('baraat_dancers', 720)], -580)},
           events(baraat=card('il_baraat_dance', 400)),
           preview=['Baraat', 'Dholak Geet', 'Nikah Ceremony', 'Valima Reception'])

# The same groom and bride all through a story. Two looks exist in the pictures so far:
#  bearded groom (navy sherwani / navy suit) and a bride with long wavy black hair: valima_hugs, couple_chairs,
#    nikah_family, stage_family cut-outs and the Reception Evening painting;
#  clean-shaven groom: couple_nikah/valima/red cut-outs, the walking clip and the Nikah-with-Family,
#    Couple-on-Stage and Mehndi-Sofa paintings.
BEARD_EVENTS = {
    r'haldi|ubtan|manjha|manja': card('il_haldi_family'),
    r'nikah|nikkah|nikha|nikaah': card('il_ivory_frame', None, [standing('nikah_family', 620)], -380),
    r'reception': card('il_reception_suit'),
    r'valima|walima|dawat': card('il_valima_hall', None, [standing('valima_hugs', 760)], -330),
}
CLEAN_EVENTS = {
    r'haldi|ubtan|manjha|manja': card('il_haldi_family'),
    r'mehndi|mehendi|henna': card('il_mehndi_sofa'),
    r'nikah|nikkah|nikha|nikaah': card('il_nikah_family'),
    r'valima|walima|reception|dawat': card('il_couple_chairs'),
}

# 5. Family Story: the bearded groom and his family in every scene
make_story('il_story_family', 'Family Story', -25, 'il_blush_florals', 'guitar',
           'A story with the families in it: the couple on their stage chairs, the groom with his elders at the nikah, '
           'haldi with the bride, hugs at the Valima and everyone together on stage at the end.',
           {'bismillah': card('il_floral_arch', 40), 'invite': card('il_royal_doors', 0),
            'couple': card('il_rose_courtyard', 100, [standing('couple_chairs', 700)], -360),
            'groom': card('il_ivory_frame', 200, [standing('nikah_family', 620)], -380),
            'bride': card('il_haldi_family', 300),
            'save': card('il_reception_suit', 500),
            'closing': card('il_blush_florals', 700, [standing('stage_family', 800)], -330)},
           events(first=BEARD_EVENTS),
           preview=['Valima', 'Nikah Ceremony', 'Haldi', 'Reception'])

# 6. Mehndi & Haldi Story: the clean-shaven groom throughout
make_story('il_story_mehndi', 'Mehndi & Haldi Story', -26, 'il_mehndi_sofa', 'guitar',
           'A colourful story: mehndi drapes, haldi with the family, the couple on the sofa, the nikah with '
           'the elders and the couple on stage at the Valima.',
           {'bismillah': card('il_mehndi_canopy', 40), 'invite': card('il_manjha_drapes', 100),
            'groom': card('il_nikah_family', 300), 'bride': card('il_haldi_family', 100),
            'save': card('il_couple_chairs', 400),
            'closing': card('il_floral_arch', 800, [walking_clip(600, 30)])},
           events(first=CLEAN_EVENTS),
           preview=['Mehndi', 'Haldi', 'Dholak Geet', 'Nikah Ceremony'])


# ---- Sketch stories: the same scenes drawn in pencil (tools/make_sketch.py -> worker/templates/sk_*/background.mp4)
def sk(n, bg_from=None, slots=None, dy=None):
    """A card on the pencil-sketch version of painting n, with dark sepia text."""
    d = card(n, bg_from, slots, dy)
    d['background'] = f'../sk_{n[3:]}/background.mp4'
    d['look']['ink_colors'] = INK
    return d


def sk_standing(pic, height):
    return standing('sk_' + pic, height)


SK_EVENTS = {
    r'mehndi|mehendi|henna': sk('il_mehndi_canopy'),
    r'haldi|ubtan|manjha|manja': sk('il_manjha_drapes'),
    r'sangeet|sangit|dholki|dholak|geet': sk('il_dholak_geet'),
    r'baraat|barat|shaadi|shadi|wedding': sk('il_baraat_fireworks', 300, [sk_standing('baraat_dancers', 700)], -580),
    r'rukhsati|ruksati|rukhsat|vidaai|bidaai': sk('il_rukhsati_doli'),
    r'reception': sk('il_couple_chairs'),
    r'valima|walima|dawat': sk('il_valima_hall'),
    r'nikah|nikkah|nikha|nikaah': sk('il_nikah_family'),
}


def make_sketch_story(name, title, order, couple, music, about, per_card, ev, preview=None):
    make_story(name, title, order, 'il_blush_florals', music, about, per_card, ev, preview)
    t = json.loads((ROOT / name / 'template.json').read_text(encoding='utf-8'))
    t['tags'] = STORY_TAGS + ['Sketch']
    t['background'] = '../sk_blush_florals/background.mp4'
    t['ink_colors'] = INK
    out = ROOT / name / 'template.json'
    out.write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')


# 7. Sketch Wedding Story: the classic story in pencil, clean-shaven groom
make_sketch_story('sk_story_classic', 'Pencil Sketch Story', -27, None, 'guitar',
                  'The whole wedding drawn in pencil on cream paper: arches, the mosque under the moon, the nikah with '
                  'the elders, the baraat with the dhol and the doli, with a soft touch of colour.',
                  {'bismillah': sk('il_floral_arch', 40), 'invite': sk('il_ivory_frame', 100),
                   'couple': sk('il_mughal_courtyard', 200, [sk_standing('couple_nikah', 620)], -360),
                   'groom': sk('il_moonlit_arch', 300), 'bride': sk('il_rose_courtyard', 500),
                   'save': sk('il_blush_florals', 700), 'closing': sk('il_mughal_courtyard', 900)},
                  SK_EVENTS,
           preview=['Nikah Ceremony', 'Baraat', 'Rukhsati', 'Mehndi'])

# 8. Sketch Family Story: the bearded groom with his family, all in pencil
make_sketch_story('sk_story_family', 'Sketch Family Story', -28, None, 'guitar',
                  'Pencil sketches of the families: the couple on their chairs, the elders at the nikah, haldi with '
                  'the bride, hugs at the Valima, dancers at the baraat and everyone together at the end.',
                  {'bismillah': sk('il_floral_arch', 40), 'invite': sk('il_ivory_frame', 100),
                   'couple': sk('il_rose_courtyard', 100, [sk_standing('couple_chairs', 700)], -360),
                   'groom': sk('il_ivory_frame', 200, [sk_standing('nikah_family', 620)], -380),
                   'bride': sk('il_haldi_family', 300), 'save': sk('il_reception_suit', 500),
                   'closing': sk('il_blush_florals', 700, [sk_standing('stage_family', 800)], -330)},
                  {**{r'nikah|nikkah|nikha|nikaah': sk('il_ivory_frame', None, [sk_standing('nikah_family', 620)], -380),
                      r'haldi|ubtan|manjha|manja': sk('il_haldi_family'),
                      r'reception': sk('il_reception_suit'),
                      r'valima|walima|dawat': sk('il_valima_hall', None, [sk_standing('valima_hugs', 760)], -330),
                      r'baraat|barat|shaadi|shadi|wedding': sk('il_baraat_fireworks', 300, [sk_standing('baraat_dancers', 700)], -580)},
                   **{k: v for k, v in SK_EVENTS.items() if not any(w in k for w in ('nikah', 'haldi', 'reception', 'valima', 'baraat'))}},
           preview=['Valima', 'Baraat', 'Haldi', 'Nikah Ceremony'])


# 9. Sketched people on colourful paintings: pencil characters (bearded groom) over the painted scenes
def mix(n, bg_from=None, pic=None, height=0, dy=None):
    return card(n, bg_from, [sk_standing(pic, height)] if pic else None, dy)


make_story('sk_story_colour', 'Sketch Characters Story', -29, 'il_blush_florals', 'guitar',
           'Pencil-drawn people on light, colourful paintings: the couple on their chairs, the elders at the nikah, '
           'the women with the dholak, dancers at the baraat, hugs at the Valima and the whole family at the end.',
           # only light paintings here, so the pencil people stand out
           {'bismillah': card('il_floral_arch', 40), 'invite': card('il_royal_doors', 0),
            'couple': mix('il_rose_courtyard', 100, 'couple_chairs', 700, -360),
            'groom': mix('il_ivory_frame', 200, 'nikah_family', 620, -380),
            'bride': mix('il_blush_florals', 300, 'dholak_women', 560, -380),
            'save': mix('il_moonlit_arch', 500, 'couple_suit', 760, -330),
            'closing': mix('il_blush_florals', 700, 'stage_family', 720, -330)},
           {r'mehndi|mehendi|henna': mix('il_floral_arch', 300, 'dholak_women', 560, -380),
            r'haldi|ubtan|manjha|manja': card('il_blush_florals', 600),
            r'sangeet|sangit|dholki|dholak|geet': mix('il_blush_florals', None, 'dholak_women', 560, -380),
            r'baraat|barat|shaadi|shadi|wedding': mix('il_floral_arch', 600, 'baraat_dancers', 700, -380),
            r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card('il_rukhsati_doli'),
            r'reception': mix('il_moonlit_arch', 200, 'couple_suit', 760, -330),
            r'valima|walima|dawat': mix('il_ivory_frame', 400, 'valima_hugs', 760, -330),
            r'nikah|nikkah|nikha|nikaah': mix('il_mughal_courtyard', None, 'nikah_family', 620, -380)},
           preview=['Baraat', 'Nikah Ceremony', 'Valima', 'Dholak Geet'])
_t = json.loads((ROOT / 'sk_story_colour' / 'template.json').read_text(encoding='utf-8'))
_t['tags'] = STORY_TAGS + ['Sketch']
(ROOT / 'sk_story_colour' / 'template.json').write_text(json.dumps(_t, indent=2, ensure_ascii=False), encoding='utf-8')


def small(pic, height=540):  # a small couple at the foot of the arch, the words above (like printed arch cards)
    return [standing(pic, height)]


ARCH = 'il_floral_arch'
make_story('il_story_archcouple', 'Rose Arch Little Couple', -26.2, ARCH, 'guitar',
           'One rose arch all the way through, with a small painted couple under the words on every card: '
           'walking in together, standing for the couple card, seated side by side at the nikah and dressed up '
           'for the reception.',
           {'bismillah': card(ARCH, 0, small('couple_valima'), -320), 'invite': card(ARCH, 150),
            'couple': card(ARCH, 300, small('couple_nikah', 600), -330),
            'groom': card(ARCH, 450, small('couple_valima'), -320), 'bride': card(ARCH, 600, small('couple_red'), -320),
            'save': card(ARCH, 750, small('couple_suit'), -320), 'closing': card(ARCH, 900)},
           {r'mehndi|mehendi|henna': card(ARCH, 300, small('couple_red'), -320),
            r'haldi|ubtan|manjha|manja': card(ARCH, 450, small('couple_nikah'), -320),
            r'sangeet|sangit|dholki|dholak|geet': card(ARCH, 600, small('couple_red'), -320),
            r'baraat|barat|shaadi|shadi|wedding': card(ARCH, 750, small('couple_valima'), -320),
            r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card(ARCH, 900, small('couple_nikah'), -320),
            r'reception': card(ARCH, 150, small('couple_suit'), -320),
            r'valima|walima|dawat': card(ARCH, 150, small('couple_valima'), -320),
            r'nikah|nikkah|nikha|nikaah': card(ARCH, None, small('couple_chairs', 470), -300)},
           preview=['Nikah Ceremony', 'Reception', 'Mehndi', 'Valima'])
_t = json.loads((ROOT / 'il_story_archcouple' / 'template.json').read_text(encoding='utf-8'))
_t['date_layout'] = 'split'  # big date beside the weekday and time, as on printed arch cards
(ROOT / 'il_story_archcouple' / 'template.json').write_text(json.dumps(_t, indent=2, ensure_ascii=False), encoding='utf-8')


SAGE = 'il_sage_arch'
make_story('il_story_sagearch', 'Sage Arch Little Couple', -26.3, SAGE, 'guitar',
           'One sage and ivory rose arch all the way through, with a small painted couple under the words: walking '
           'in together, reading their invitation on the sofa at the nikah, and in ivory for the reception.',
           {'bismillah': card(SAGE, 0, small('sage_walk', 600), -330), 'invite': card(SAGE, 150),
            'couple': card(SAGE, 300),  # the design's own couple card already has the reception couple
            'groom': card(SAGE, 450), 'bride': card(SAGE, 600),
            'save': card(SAGE, 750, small('sage_sofa', 470), -300), 'closing': card(SAGE, 900)},
           {r'mehndi|mehendi|henna': card(SAGE, 300, small('sage_walk', 600), -330),
            r'haldi|ubtan|manjha|manja': card(SAGE, 450, small('sage_walk', 600), -330),
            r'sangeet|sangit|dholki|dholak|geet': card(SAGE, 600, small('sage_sofa', 470), -300),
            r'baraat|barat|shaadi|shadi|wedding': card(SAGE, 750, small('sage_reception', 620), -340),
            r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card(SAGE, 900, small('sage_walk', 600), -330),
            r'valima|walima|reception|dawat': card(SAGE, 150, small('sage_reception', 620), -340),
            r'nikah|nikkah|nikha|nikaah': card(SAGE, None, small('sage_sofa', 470), -300)},
           preview=['Nikah Ceremony', 'Reception', 'Mehndi', 'Valima'])
_t = json.loads((ROOT / 'il_story_sagearch' / 'template.json').read_text(encoding='utf-8'))
_t['date_layout'] = 'split'
(ROOT / 'il_story_sagearch' / 'template.json').write_text(json.dumps(_t, indent=2, ensure_ascii=False), encoding='utf-8')

print('wrote', len(D) + 11, 'designs')
