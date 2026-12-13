"""Kling Card Story: three Kling clips of a jewelled card (bow reveal, card that opens to a large blank panel, standing card
with an oval panel that turns) with the words written on the panel, bent with it frame by frame.

    REF=125 python tools/track_card.py cs_kl_open <out> open.mp4 120,585,990,585,990,1740,120,1740
    python tools/track_card.py cs_kl_stand <out> stand.mp4 200,770,900,770,880,1620,150,1560
    python tools/make_card_story_kl.py
(open.mp4 = bow 1.6 s + the card opening + its last 1.6 s back and forth; stand.mp4 = the standing card forward and
backward; both cropped 720x1280 without the Kling mark.)
"""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'ivory_jharokha' / 'template.json').read_text(encoding='utf-8'))

INK = {'script': [86, 30, 104], 'caps': [70, 44, 100], 'serif': [64, 40, 86], 'art': [110, 70, 140]}
OPEN = '../cs_kl_open_f/background.mp4'
FLIP = '../cs_fl_stand_f/background.mp4'

# scene: (clip, start frame = track ref, text centre x, width, (top, bottom), delay of the words in frames)
PLAN = {
    'bismillah': (FLIP, 151, 300, 548, 380, (850, 1340), 140),
    'invite':    (OPEN, 199, 199, 555, 740, (600, 1740), 18),
    'couple':    (FLIP, 151, 300, 548, 380, (850, 1340), 140),
    'groom':     (OPEN, 247, 247, 555, 640, (680, 1640), 18),
    'bride':     (OPEN, 199, 199, 555, 740, (600, 1740), 18),
    'event':     (OPEN, 247, 247, 555, 640, (680, 1640), 18),
    'save':      (FLIP, 151, 300, 548, 380, (850, 1340), 140),
    'closing':   (FLIP, 151, 300, 548, 380, (850, 1340), 140),
}

scenes = []
for sc in copy.deepcopy(base['scenes']):
    if sc['id'] not in PLAN:
        continue
    clip, start, ref, cx, width, box, delay = PLAN[sc['id']]
    sc['start_frame'], sc['end_frame'] = start, start + 240
    sc.pop('bg_from', None)
    sc['background_override'] = clip
    sc['track'] = True
    sc['track_ref'] = ref
    sc.update(auto_place=False, fit_box=list(box), fit_all=True, sized_for_phone=False,
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': INK})
    for x in sc['slots']:
        x['x'] = cx
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width)
        if 'in' in x:
            x['in'] += delay
    sc['transition_in'] = 'cut' if sc['id'] == 'bismillah' else 'fade'
    scenes.append(sc)

tpl = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
tpl.update(name='cs_fl_story', title='Jewelled Card Flip', order=-34.0, category='marriage',
           description='A jewelled card that turns toward you: as it comes to the front the names, date and places '
                       'appear on its oval; the parents\' lines are on the card that opens.',
           tags=['Nikah', 'Valima', 'Floral', 'Night & gold', 'Animated', 'Story'],
           fonts={'script': 'PinyonScript-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'},
           ink_colors=INK, music_id='romantic', animated=True, opening='none', background=FLIP,
           preview_scene='couple', preview_at=0.45, preview_events=['Nikah Ceremony', 'Valima'], scenes=scenes)
out = ROOT / 'cs_fl_story'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', out / 'template.json')
