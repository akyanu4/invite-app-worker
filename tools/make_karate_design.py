"""Writes worker/templates/bd_karate/template.json (backgrounds: tools/make_karate_story.py).

A story: the bow and stance (name card), the kick that splits the board (no words), the family lifts the champion (host card),
the event card on a soft still, the closing card. Based on the Sports Stadium design.
"""
import copy, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'bd_sports' / 'template.json').read_text(encoding='utf-8'))
conf = {s['id']: s for s in json.loads((ROOT / 'birthday_confetti' / 'template.json').read_text(encoding='utf-8'))['scenes']}

# id: (background, start, end, transition, fit_box, width)
PLAN = [
    ('intro', 'bg_intro.mp4', 0, 240, 'cut', [1230, 1810], 860),
    ('action', 'bg_action.mp4', 240, 480, 'fade', None, 860),
    ('family', 'bg_family.mp4', 480, 690, 'fade', [110, 640], 860),
    ('event', 'bg_event.mp4', 690, 960, 'fade', [380, 1500], 860),
    ('close', 'bg_close.mp4', 960, 1200, 'fade', [60, 360], 860),
]
scenes = []
for sid, bg, a, b, tr, box, width in PLAN:
    src = conf['intro' if sid == 'action' else sid]
    sc = copy.deepcopy(src)
    sc.update(id=sid, start_frame=a, end_frame=b, transition_in=tr, background_override=bg, bg_from=0, auto_place=False,
              sized_for_phone=True, look={'text_dy': 0, 'max_text_width': width, 'ink_colors': base['ink_colors']})
    if sid == 'action':
        sc['slots'] = []
    else:
        sc.update(fit_box=box, fit_all=True)
    scenes.append(sc)

tpl = {k: v for k, v in base.items() if k != 'scenes'}
tpl.update(name='bd_karate', title='Karate Champion Birthday',
           description='A cartoon karate story in a sunlit dojo: the bow and stance, a kick that splits the board, the family lifts the champion on their shoulders in golden confetti.',
           tags=['Kids', 'Sports', 'Story', 'Animated'], order=-15.0, text_panel=1.0, background='bg_intro.mp4', preview_scene='intro', preview_at=0.65,
           scenes=scenes)
out = ROOT / 'bd_karate'
(out / 'template.json').write_text(json.dumps(tpl, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', out / 'template.json')
