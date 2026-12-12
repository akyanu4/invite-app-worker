"""A story design: every card sits on a different Google Flow background (gold scroll, ivory roses, the easel hall,
blush arch, blue curtain, blue crystal, silver arch, pink ribbon), crossfading from one to the next. Each background
is the steady loop made by tools/make_flow_frames.py, and each card keeps the text area and ink of its own design.

    python tools/make_story_design.py
"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'emerald_gold' / 'template.json').read_text(encoding='utf-8'))
by_id = {s['id']: s for s in base['scenes']}
PLUM = {'script': [128, 40, 62], 'caps': [96, 52, 44], 'serif': [84, 56, 50], 'art': [158, 116, 56]}
NAVY = {'script': [28, 52, 112], 'caps': [30, 46, 88], 'serif': [36, 52, 90], 'art': [40, 70, 130]}
BROWN = {'script': [96, 62, 20], 'caps': [92, 64, 30], 'serif': [76, 52, 28], 'art': [150, 108, 40]}
DARK = {'script': [62, 40, 12], 'caps': [62, 40, 12], 'serif': [62, 40, 12], 'art': [130, 92, 30]}
IVORY = {'script': [246, 236, 214], 'caps': [240, 232, 216], 'serif': [236, 230, 220], 'art': [226, 222, 210]}

# card -> (background folder, fit_box [top, bottom], text width, ink)
STORY = [
    ('bismillah', 'fr_gold', [660, 1560], 400, BROWN),
    ('invite', 'fr_rose', [640, 1380], 430, DARK),
    ('couple', 'fr_easel', [500, 1180], 470, BROWN),
    ('groom', 'fr_blush_arch', [560, 1420], 560, PLUM),
    ('bride', 'fr_curtain', [520, 1480], 560, IVORY),
    ('event', 'fr_blue_crystal', [560, 1420], 540, NAVY),
    ('save', 'fr_navy_moon', [520, 1440], 560, IVORY),
    ('closing', 'fr_pink_ribbon', [400, 1300], 620, PLUM),
]


def card(sid, name, box, width, ink, wait=30):
    sc = copy.deepcopy(by_id[sid])
    sc.update(start_frame=0, end_frame=300, bg_from=0, background_override=f'../{name}/background.mp4',
              fit_box=box, fit_all=True, auto_place=False, sized_for_phone=True,
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': ink})
    for x in sc['slots']:
        x['in'] = x.get('in', 0) + wait
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width + 60)
    return sc


name = 'fr_story'
scenes = [card(*s) for s in STORY]
scenes[0]['transition_in'] = 'cut'
t = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
t.update(name=name, title='Many Rooms Story',
         description='A story that moves through eight rooms: gold scroll, ivory roses, a floral easel hall, a peony arch, a fairy-light curtain, a crystal frame, a silver arch and a ribbon frame. Each card gets its own background.',
         order=-13.4, background='../fr_gold/background.mp4', preview_scene='event', preview_at=0.8, opening='none',
         lettering='champagne', ink_colors=BROWN, music_id='guitar', animated=True, category='marriage',
         tags=['Light', 'Gold', 'Floral', 'Animated', 'Story'], text_panel=0.35, text_halo=0.6, scenes=scenes)
(ROOT / name).mkdir(exist_ok=True)
(ROOT / name / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote', name)
