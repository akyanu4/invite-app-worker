"""Four framed designs animated like the Emerald Mughal Doors story, from Google Flow clips: the story opens on
the frame coming alive (roses sway, ribbons flutter, a sparkle swirl circles it, petals fall) with no words, then
every card plays the clip's last moments (petals and sparkle drifting) in a loop at a steady size, so nothing snaps
or moves backward between cards, while its words come in on the frame's open panel. Backgrounds: tools/make_flow_frames.py. Slots from Emerald & Gold.

    python tools/make_frame_designs.py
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
IVORY = {'script': [246, 236, 214], 'caps': [240, 232, 216], 'serif': [236, 230, 220], 'art': [226, 222, 210]}


def card(sid, name, box, width, ink, clip='background.mp4', wait=30):
    sc = copy.deepcopy(by_id[sid])
    sc.update(start_frame=0, end_frame=300, bg_from=0, background_override=f'../{name}/{clip}',
              fit_box=box, fit_all=True, auto_place=False, sized_for_phone=True,
              look={'text_dy': 0, 'max_text_width': width, 'ink_colors': ink})
    for x in sc['slots']:
        x['in'] = x.get('in', 0) + wait
        if x.get('max_width'):
            x['max_width'] = min(x['max_width'], width + 60)
    return sc


def design(name, title, about, order, box, width, ink, lettering, tags):
    intro = {'id': 'frame', 'start_frame': 0, 'end_frame': round(json.loads((ROOT / name / 'flow.json').read_text())['intro'] * 30), 'bg_from': 0, 'transition_in': 'cut',
             'background_override': f'../{name}/intro.mp4', 'auto_place': False, 'slots': []}
    scenes = [intro] + [card(s, name, box, width, ink) for s in
                        ('bismillah', 'invite', 'couple', 'groom', 'bride', 'event', 'save', 'closing')]
    scenes[1]['transition_in'] = 'fade'  # the opening dissolves into the first card (the same picture, the petals start afresh)
    t = {k: v for k, v in base.items() if k not in ('scenes', 'music', 'music_align')}
    t.update(name=name, title=title, description=about, order=order, background='background.mp4',
             preview_scene='event', preview_at=0.8, opening='none', lettering=lettering, ink_colors=ink,
             music_id='guitar', tags=tags, animated=True, category='marriage', scenes=scenes)
    (ROOT / name / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')


design('fr_pink_ribbon', 'Blush Ribbon Frame',
       'Pink roses bloom and satin bows flutter around a gilded frame as a gold sparkle swirl circles it and petals fall.',
       -14.1, [400, 1300], 620, PLUM, 'champagne', ['Light', 'Pink', 'Floral', 'Animated', 'Story'])
design('fr_blush_arch', 'Blush Peony Arch',
       'A peony and rose arch sways and its drapes flutter; gold sparkle circles the blush archway as petals fall.',
       -14.0, [560, 1420], 560, PLUM, 'modern', ['Light', 'Pink', 'Floral', 'Arch', 'Animated', 'Story'])
design('fr_blue_crystal', 'Blue Crystal Ribbon',
       'Sapphire bows flutter and crystals twinkle on a powder-blue frame as silver sparkle swirls and jasmine falls.',
       -13.9, [560, 1420], 540, NAVY, 'classic', ['Light', 'Blue', 'Floral', 'Animated', 'Story'])
design('fr_navy_moon', 'Moonlit Silver Arch',
       'A navy and silver Mughal arch by moonlit domes: lanterns flicker, jasmine garlands sway, sparkle and petals fall.',
       -13.8, [520, 1440], 560, IVORY, 'royal', ['Dark', 'Blue', 'Mughal', 'Arch', 'Animated', 'Story'])
design('fr_gold', 'Royal Gold Scroll',
       'A gilded baroque frame with a royal crest and golden quill; light rays sweep the parchment as gold sparkle drifts down.',
       -13.7, [660, 1560], 470, BROWN, 'royal', ['Light', 'Gold', 'Royal', 'Animated', 'Story'])
design('fr_rose', 'Ivory Rose Wreath',
       'A wreath of ivory roses glows around a golden oval as gold sparkle swirls and petals drift down.',
       -13.6, [640, 1380], 520, BROWN, 'champagne', ['Light', 'Ivory', 'Floral', 'Animated', 'Story'])
design('fr_curtain', 'Blue Fairy-Light Curtain',
       'Powder-blue sheer drapes with twinkling fairy lights and roses; pink and white petals float down.',
       -13.5, [520, 1480], 560, IVORY, 'classic', ['Dark', 'Blue', 'Floral', 'Animated', 'Story'])
print('wrote 7 designs')
