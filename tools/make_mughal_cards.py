"""Two designs from animated card clips (palace doors opening, an invitation card unfolding, a gilded frame with
falling petals): Emerald Mughal Doors (deep green and gold, night) and Ivory Rose Courtyard (ivory, blush and gold).
Each card plays its clip, then the words come in on the card's open panel while the last picture slowly pushes in.
The cards' slots come from Emerald & Gold; each card's text box is the clip's open panel.

    python tools/make_mughal_cards.py
"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
base = json.loads((ROOT / 'emerald_gold' / 'template.json').read_text(encoding='utf-8'))
by_id = {s['id']: s for s in base['scenes']}

# the open panel of each clip's last picture (1080x1920): text box [top, bottom], widest line, words wait (frames)
PANEL = {
    'mg_card_emerald': ([700, 1330], 400, 84),   # the green middle leaf of the unfolded screen
    'mg_frame_emerald': ([810, 1570], 600, 30),  # the green panel inside the gilded arch frame
    'iv_card_unfold': ([650, 1300], 500, 84),    # the ivory middle of the unfolded card
    'iv_frame_petals': ([580, 1640], 660, 24),   # the ivory oval inside the gilded frame
}
GOLD = {'script': [232, 196, 120], 'caps': [240, 222, 180], 'serif': [244, 232, 206], 'art': [226, 190, 110]}
PLUM = {'script': [128, 40, 58], 'caps': [92, 52, 36], 'serif': [80, 56, 44], 'art': [150, 112, 50]}


def card(sid, folder, ink):
    sc = copy.deepcopy(by_id[sid])
    box, width, wait = PANEL[folder]
    for k in ('bg_from', 'start_frame'):
        sc.pop(k, None)
    sc.update(start_frame=0, end_frame=300, bg_from=0, background_override=f'../{folder}/background.mp4',
              fit_box=box, fit_all=True, auto_place=False, sized_for_phone=True,
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': ink})
    if sid == 'event' and folder == 'mg_frame_emerald':  # a long address: up into the arch, clear of the foot
        sc['fit_box'] = [720, 1430]
    if sid == 'couple' and folder == 'mg_frame_emerald':  # above the petals that drift across the frame's foot
        sc['fit_box'] = [760, 1420]
    for x in sc['slots']:  # the words wait for the card to open
        x['in'] = x.get('in', 0) + wait
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width + 60)
    return sc


def intro(sid, folder, frames=120):  # the doors open: no words
    return {'id': sid, 'start_frame': 0, 'end_frame': frames, 'bg_from': 0, 'transition_in': 'cut',
            'background_override': f'../{folder}/background.mp4', 'auto_place': False, 'slots': []}


def design(name, title, about, order, court, doors, leaf, frame, ink, lettering, tags):
    scenes = [intro('courtyard', court, 100), intro('doors', doors),
              card('bismillah', leaf, ink), card('invite', frame, ink), card('couple', frame, ink),
              card('groom', frame, ink), card('bride', frame, ink), card('event', frame, ink),
              card('save', frame, ink), card('closing', leaf, ink)]
    scenes[1]['transition_in'] = 'fade'  # the courtyard, then the doors
    scenes[2]['transition_in'] = 'fade'
    t = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
    t.update(name=name, title=title, description=about, order=order, background=f'../{frame}/background.mp4',
             preview_scene='event', preview_at=0.8, opening='none', lettering=lettering, ink_colors=ink,
             music_id='guitar', tags=tags, animated=True, category='marriage', scenes=scenes)
    (ROOT / name).mkdir(exist_ok=True)
    (ROOT / name / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')


design('mg_emerald_doors', 'Emerald Mughal Doors',
       'A lantern-lit courtyard pool, then carved palace doors open onto a lantern-lit hall; an emerald screen unfolds and a gilded arch frame '
       'glows among rose petals for the names and each function.',
       -14.3, 'mg_courtyard_night', 'mg_doors_emerald', 'mg_card_emerald', 'mg_frame_emerald', GOLD, 'royal',
       ['Dark', 'Emerald', 'Mughal', 'Animated', 'Story'])
design('iv_rose_courtyard', 'Ivory Rose Courtyard',
       'A fountain courtyard among roses, then ivory doors open; a cream card unfolds among candles and a gilded ivory frame '
       'catches falling petals for the names and each function.',
       -14.2, 'iv_courtyard_fountain', 'iv_doors_rose', 'iv_card_unfold', 'iv_frame_petals', PLUM, 'champagne',
       ['Light', 'Ivory', 'Floral', 'Mughal', 'Animated', 'Story'])
print('wrote 2 designs')
