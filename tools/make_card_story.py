"""Lavender Card Story: one embossed invitation card told as a short film (backgrounds from tools/make_card_clips.py,
generated in Google Flow). A bow fills the frame, the card opens onto a blank panel, and the words of each part of the
invitation are set on that panel: Bismillah, the invitation, the couple, the groom, the bride, each function and the
dates, ending on the open card.

    python tools/make_card_clips.py cs_lav worker/templates <4 clips>      # the three backgrounds
    python tools/make_card_story.py                                          # the design
"""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

# deep plum on the pearl-lilac panel
INK = {'script': [104, 40, 110], 'caps': [92, 62, 112], 'serif': [80, 52, 96], 'art': [124, 88, 150]}
OPEN, PANEL, STAND = '../cs_lav_open/background.mp4', '../cs_lav_panel/background.mp4', '../cs_lav_stand/background.mp4'
FPS = 30000 / 1001

# per scene: clip, first frame in the clip, length in frames, text centre x, width, [top, bottom], delay of the words
# (px measured on the real frames: the open card's panel, the close-up panel and the standing card's panel)
PLAN = {
    'bismillah': (OPEN, 0, 420, 700, 540, (480, 1450), 255),   # bow, the card opens (about 8.5 s), then the words
    'invite':    (PANEL, 0, 240, 765, 520, (330, 1600), 0),
    'couple':    (STAND, 0, 360, 585, 440, (420, 1210), 165),   # the second card slides in and stands up first
    'groom':     (OPEN, 360, 240, 700, 540, (480, 1450), 0),
    'bride':     (PANEL, 240, 240, 750, 480, (330, 1600), 0),
    'event':     (OPEN, 360, 300, 700, 520, (480, 1450), 0),
    'save':      (STAND, 240, 300, 585, 440, (420, 1210), 0),
    'closing':   (OPEN, 360, 300, 700, 540, (480, 1450), 0),
}
# every function sits on the open card (the close-up panel is off to the right, so its words need another centre)
EV = {}

scenes = []
for sc in copy.deepcopy(base['scenes']):
    if sc['id'] not in PLAN:
        continue
    clip, start, length, cx, width, box, delay = PLAN[sc['id']]
    sc['start_frame'], sc['end_frame'] = start, start + length
    sc.pop('bg_from', None)
    sc['background_override'] = clip
    sc.update(auto_place=False, fit_box=list(box), fit_all=True, sized_for_phone=True,
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': INK})
    for x in sc['slots']:
        x['x'] = cx
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width)
        if delay and 'in' in x:
            x['in'] += delay
    if sc['id'] == 'bismillah':
        sc['transition_in'] = 'cut'
    if sc.get('repeat') == 'events' and EV:
        sc['event_backgrounds'] = {pat: {'background': c, 'bg_from': f,
                                         'look': {'text_dy': 0, 'max_text_width': width, 'ink_colors': INK},
                                         'fit_box': list(box)} for pat, (c, f) in EV.items()}
    scenes.append(sc)

tpl = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align', 'defaults')}
tpl['defaults'] = base['defaults']
tpl.update(name='cs_lav_story', title='Lavender Card Story', order=-31.0, category='marriage',
           description='A lavender embossed invitation card with a satin bow: the bow fills the frame, the card opens '
                       'onto a pearl panel and the names, the date and the places are written on it.',
           tags=['Nikah', 'Valima', 'Floral', 'Night & gold', 'Animated', 'Story'], fonts={
               'script': 'PinyonScript-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'},
           ink_colors=INK, music_id='romantic', animated=True, opening='none', background=OPEN.replace('../', '../'),
           preview_scene='event', preview_at=0.8, preview_events=['Nikah Ceremony', 'Valima'], scenes=scenes)
out = ROOT / 'cs_lav_story'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', out / 'template.json')
