"""Marble Inlay Story (faceless): a white marble panel in a Mughal courtyard opens the video, the names are written
on it and the camera moves into the panel, the Bismillah appears there in emerald, then a rose frame, the couple in
a marble gazebo by a swan pool with the families on the plaque, a picture for each function (titles with the date
and time on one line at the top), and a dua at the end.

    python tools/make_marble_story.py worker/templates
"""
import copy, json, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'worker/templates')
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

INK = {'script': [120, 32, 70], 'caps': [80, 52, 22], 'serif': [58, 42, 30], 'art': [150, 112, 48]}  # deep bronze capitals: fine Cormorant strokes stay clear on a phone
EMERALD = {'script': [22, 92, 70], 'caps': [80, 52, 22], 'serif': [52, 64, 52], 'art': [24, 108, 80]}
DEEP = {'script': [104, 18, 50], 'caps': [92, 60, 26], 'serif': [62, 42, 30], 'art': [120, 84, 30]}  # on pink/cream pictures: maroon names, antique gold-brown capitals, soft ink details
NIGHT = {'script': [252, 230, 178], 'caps': [255, 248, 232], 'serif': [250, 242, 224], 'art': [240, 206, 128]}  # light ivory on the night sky


def card(n, dy=0, width=640, ink=INK, frm=None, date='pipe'):
    d = {'background': f'../{n}/background.mp4',
         'look': {'text_dy': dy, 'max_text_width': width, 'ink_colors': ink, 'date_layout': date}}
    d['bg_from'] = 0  # every card starts at the beginning of its filmed clip, so the movement is always seen
    return d


per = {'bismillah': card('mi_panel_close', 0, 560, EMERALD, 0), 'invite': card('mi_rose_frame', 0, 600, INK, 0),
       'couple': card('mi_gazebo', 0, 520, INK, 0), 'groom': card('mi_rose_frame', 0, 600, INK, 150),
       'bride': card('mi_rose_frame', 0, 600, INK, 300), 'save': card('mi_rose_frame', 0, 600, INK, 450),
       'closing': card('mi_panel_close', 0, 600, EMERALD, 1200)}  # ends on the marble panel it opened on
per['closing']['bg_from'] = 1200  # the doves already settled on the panel (the opening shows them landing)
ev = {r'haldi|ubtan|manjha|manja': card('mi_haldi', -560, 720, DEEP),
      r'mehndi|mehendi|henna': card('mi_nikah', -560, 820, DEEP, 200),
      r'sangeet|sangit|dholki|dholak|geet': card('mi_haldi', -560, 720, DEEP, 200),
      r'nikah|nikkah|nikha|nikaah': card('mi_nikah', -560, 820, DEEP),
      r'baraat|barat|shaadi|shadi|wedding': card('mi_walima_night', -620, 820, NIGHT, 200),
      r'rukhsati|ruksati|rukhsat|vidaai|bidaai': card('mi_walima_night', -620, 820, NIGHT, 300),
      r'valima|walima|reception|dawat': card('mi_walima_night', -620, 820, NIGHT)}
NIGHT_SHADE = {'type': 'image', 'src': 'washes/night_top.png', 'size': 1920, 'x': 540, 'y': 960, 'in': 0, 'dur': 20,
               'reveal': 'blur', 'wash': True}  # the night sky darkened behind the words, so the address clears the arch
IVORY_GLOW = {**NIGHT_SHADE, 'src': 'washes/ivory_top.png'}  # a soft light behind the words on pink and cream
for k, v in ev.items():
    if 'mi_walima_night' in v['background']:
        v['slots'] = [NIGHT_SHADE]
    elif 'mi_nikah' in v['background'] or 'mi_haldi' in v['background']:
        v['slots'] = [IVORY_GLOW]

DUA = {'id': 'dua', 'start_frame': 0, 'end_frame': 270, 'transition_in': 'fade', 'skip_if_empty': ['dua_text'],
       'background_override': '../mi_dua/background.mp4', 'bg_from': 0, 'auto_place': False,
       # the couple with their hands raised in dua (faceless); the words sit on the plain wall under the rose garland
       'slots': [{'text': '{dua_title}', 'font': 'script', 'size': 96, 'max_width': 860, 'x': 540, 'y': 290,
                  'in': 10, 'dur': 26, 'reveal': 'blur'},
                 {'type': 'divider', 'width': 260, 'x': 540, 'y': 365, 'in': 20, 'dur': 20},
                 {'text': '{dua_text}', 'font': 'serif', 'size': 48, 'max_width': 860, 'x': 540, 'y': 475,
                  'in': 28, 'dur': 30, 'lines': 3, 'chars_per_line': 34}],
       'look': {'text_dy': 0, 'max_text_width': 860, 'ink_colors': INK},
       # the plain wall between the rose garland and the flowered screen: the words stay inside it
       'fit_box': [215, 595], 'sized_for_phone': True}

story = copy.deepcopy(base)
scenes = []
for sc in story['scenes']:
    c = per.get(sc['id'])
    if c:
        sc['background_override'], sc['look'] = c['background'], c['look']
        if 'bg_from' in c:
            sc['bg_from'] = c['bg_from']
    if sc['id'] == 'invite':  # below the gold scroll the doves land on
        pos = {'{invite_label}': (880, None), 'divider': (930, None), '{invite_hosts}': (990, 72),
               '{invite_line1}': (1140, 36), '{invite_line2}': (1215, 36)}
        for x in sc['slots']:
            k = 'divider' if x.get('type') == 'divider' else x.get('text', '')
            if k in pos:
                x['y'], z = pos[k]
                if z:
                    x['size'] = z
                if k == '{invite_hosts}':
                    x['max_width'] = 760
        sc['look'] = {**sc['look'], 'max_text_width': 680}
        sc['auto_place'] = False
    if sc['id'] in ('groom', 'bride'):  # below the gold scroll the doves land on, a little smaller to fit the frame
        w = sc['id']
        pos = {f'{{{w}_label}}': (850, 44), f'{{{w}_name}}': (930, 104), '{groom_nickname}': (1055, 72),
               f'{{{w}_relation}}': (1172, 46), f'{{{w}_parents_label}}': (1222, 42), f'{{{w}_father}}': (1296, 52)}  # the parents: calm, below the name
        pos['divider'] = (1105, None) if w == 'groom' else (1040, None)
        if w == 'bride':
            pos.update({'{bride_label}': (800, 44), '{bride_name}': (910, 104), '{bride_relation}': (1107, 46),
                        '{bride_parents_label}': (1157, 42), '{bride_father}': (1231, 52)})
        for x in sc['slots']:
            k = 'divider' if x.get('type') == 'divider' else x.get('text', '')
            if k in pos:
                x['y'], z = pos[k]
                if z:
                    x['size'] = z
        sc['look'] = {**sc['look'], 'max_text_width': 620}
        sc['auto_place'] = False
        sc['sized_for_phone'] = True  # sizes set by the typography system: name leads, the parents calm
        sc['fit_box'] = [800, 1370]  # the wide calm part of the rose frame: below it the roses close in
    if sc['id'] == 'couple':  # the names on the big plaque at the foot of the pool, the verse on the water above it
        pos = {'calligraphy/azwaja.png': (1170, None), '{couple_title}': (1236, 36), 'divider': (1280, None),
               '{groom_short}': (1405, 140), '{couple_joiner}': (1508, 64), '{bride_short}': (1605, 120)}
        for x in sc['slots']:
            k = 'divider' if x.get('type') == 'divider' else x.get('text', x.get('src', ''))
            if k in ('{couple_line}',):
                x['text'] = ''
            if k in pos:
                x['y'], z = pos[k]
                if z:
                    x['size'] = z
                if k in ('{groom_short}', '{bride_short}'):
                    x['max_width'] = 760
        sc['auto_place'] = False
        sc['fit_box'] = [1350, 1695]  # the plaque: long names, 'Daughter of' and the parents' line are fitted to it
    if sc['id'] == 'closing':  # the blessing and the families on the marble panel, as the film began
        pos = {'calligraphy/barakallah.png': (660, 120), '{closing_line}': (830, 50), 'divider': (905, None),
               '{compliments_label}': (985, 36), '{compliments}': (1150, 96)}
        for x in sc['slots']:
            k = 'divider' if x.get('type') == 'divider' else x.get('text', x.get('src', ''))
            if k in pos:
                x['y'], z = pos[k]
                if z:
                    x['size'] = z
        sc['look'] = {**sc['look'], 'text_dy': 0, 'max_text_width': 600}
        sc['auto_place'] = False
        sc['fit_box'] = [700, 1500]  # the calm marble inside the inlaid frame, clear of the doves' tails
        sc['sized_for_phone'] = True
    if sc.get('repeat') == 'events':
        sc['event_backgrounds'] = ev
        # every function picture keeps its top ~38% plain: the whole card goes there, set out compactly
        # (the one-line date pulls the lines above down and the lines below up by about 52 px: allowed for here)
        # final phone sizes (the typography system): the function leads, the date and place read at a glance
        lay = {'{title}': (190, 104), '{date}': (330, 62), '{time}': (330, 54), 'divider': (440, None),
               '{venue}': (505, 62), '{address1}': (575, 46), '{address2}': (628, 46)}
        for x in sc['slots']:
            k = 'divider' if x.get('type') == 'divider' else x.get('text')
            if k in lay:
                x['y'], z = lay[k]
                if z:
                    x['size'] = z
            if k in ('{address1}', '{address2}'):  # the small lines: the text serif, in title case, not capitals
                x.update(font='serif', case='title', size=46)
        sc['auto_place'] = False
        sc['sized_for_phone'] = True
        for v in ev.values():
            v['look']['text_dy'] = 0
            # the plain top of each function's picture: the words are fitted into it, never onto the flowers
            v['fit_box'] = [110, 640] if 'mi_walima_night' in v['background'] else [120, 660]
    if sc['id'] == 'closing':
        scenes.append(copy.deepcopy(DUA))
    scenes.append(sc)
story.update(name='mi_story_marble', title='Marble Inlay Story', order=-26.4, scenes=scenes, music_id='guitar',
             category='marriage', background='../mi_panel_close/background.mp4', opening='marblepanel', animated=True, divider='scroll',
             preview_scene='event', preview_events=['Nikah Ceremony', 'Haldi', 'Valima', 'Mehndi'],
             description='A white marble panel with emerald inlay in a Mughal courtyard opens the video and the '
                         'names are written on it; the couple in a marble gazebo by the swans, haldi with the '
                         'family, the nikah at the jali screen and the walima under the lights at night.',
             tags=['Nikah', 'Haldi', 'Valima', 'Illustrated', 'Story', 'Faceless'])
(ROOT / 'mi_story_marble').mkdir(exist_ok=True)
(ROOT / 'mi_story_marble' / 'template.json').write_text(json.dumps(story, indent=2, ensure_ascii=False),
                                                        encoding='utf-8')
print('wrote mi_story_marble')
