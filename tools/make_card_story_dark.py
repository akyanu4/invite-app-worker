"""Jewelled Card Story (dark purple): the camera travels around an embossed, jewelled invitation card and the words
are written on its blank panel, bent with the card frame by frame (tracked: tools/track_card.py).

    python tools/track_card.py cs_dk_jew worker/templates <jewelled box clip> <polygon> [preview]
    python tools/track_card.py cs_dk_std worker/templates <standing card clip> <polygon> [preview]
    python tools/make_card_story_dark.py

Each scene's words are laid out where the card stands in the scene's first frame (px of the 1080x1920 picture):
  jew_f  the box with the white oval, camera pulling back          oval centred at x 609
  jew_r  the same, played backwards (the camera comes closer)      oval centred at x 615
  std_f  the standing card, camera coming closer (starts far)      grey panel centred at x 508
  std_r  the standing card played backwards (starts close)         grey panel centred at x 435
"""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

OVAL = {'script': [86, 30, 104], 'caps': [70, 44, 100], 'serif': [64, 40, 86], 'art': [110, 70, 140]}   # on the white oval
GREY = {'script': [58, 18, 76], 'caps': [52, 30, 80], 'serif': [48, 26, 66], 'art': [90, 50, 110]}      # on the lavender panel
J_F, J_R, S_F, S_R = ('../cs_dk_jew_f/background.mp4', '../cs_dk_jew_r/background.mp4',
                      '../cs_dk_std_f/background.mp4', '../cs_dk_std_r/background.mp4')

# per scene: clip, ink, text centre x, width, [top, bottom], delay of the words (frames)
PLAN = {
    'bismillah': (J_F, OVAL, 609, 480, (640, 1150), 24),
    'invite':    (J_R, OVAL, 615, 440, (630, 1070), 18),
    'couple':    (S_F, GREY, 530, 250, (470, 1100), 30),
    'groom':     (J_F, OVAL, 609, 480, (640, 1150), 18),
    'bride':     (J_R, OVAL, 615, 420, (630, 1000), 18),
    'event':     (J_F, OVAL, 609, 480, (640, 1150), 18),
    'save':      (S_R, GREY, 555, 380, (330, 1200), 18),
    'closing':   (J_R, OVAL, 615, 420, (630, 1000), 18),
}

scenes = []
for sc in copy.deepcopy(base['scenes']):
    if sc['id'] not in PLAN:
        continue
    clip, ink, cx, width, box, delay = PLAN[sc['id']]
    sc['start_frame'], sc['end_frame'] = 0, 240
    sc.pop('bg_from', None)
    sc['background_override'] = clip
    sc['track'] = True
    sc.update(auto_place=False, fit_box=list(box), fit_all=True, sized_for_phone=(clip not in (J_F, J_R)),
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': ink})
    k = 0.7 if clip in (J_F, J_R) else 1.0      # the oval is short: smaller letters, closer lines
    y0 = min([x['y'] for x in sc['slots'] if 'y' in x] or [0])
    for x in sc['slots']:
        if k != 1.0:
            if 'size' in x:
                x['size'] = int(x['size'] * k)
            if 'y' in x:
                x['y'] = int(box[0] + 40 + (x['y'] - y0) * k)
        x['x'] = cx
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width)
        if 'in' in x:
            x['in'] += delay
    sc['transition_in'] = 'cut' if sc['id'] == 'bismillah' else 'fade'
    scenes.append(sc)

tpl = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
tpl.update(name='cs_dk_story', title='Jewelled Card Story', order=-32.0, category='marriage',
           description='A dark purple invitation card set with silver filigree and amethysts, candles and roses; '
                       'the camera travels around it and the names, date and places are written on its panel.',
           tags=['Nikah', 'Valima', 'Floral', 'Night & gold', 'Animated', 'Story'],
           fonts={'script': 'PinyonScript-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'},
           ink_colors=OVAL, music_id='romantic', animated=True, opening='none', background=J_F,
           preview_scene='event', preview_at=0.8, preview_events=['Nikah Ceremony', 'Valima'], scenes=scenes)
out = ROOT / 'cs_dk_story'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', out / 'template.json')
