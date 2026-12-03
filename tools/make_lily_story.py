"""Blue Lily Story: white lilies, navy roses and eucalyptus on a soft blue watercolour wash. The couple's initials
in gold inside the wedding rings by the couple's silhouette, the family name below; the groom under a sehra and the
bride under a hennaed hand, each function inside a lily wreath (Valima in its own wreath) and Save the Date.
Opens straight on the monogram (no envelope); the shop's end card follows when the order has one.

    python tools/make_lily_story.py worker/templates
"""
import json, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'worker/templates')
TEAL = {'script': [20, 96, 128], 'caps': [26, 62, 96], 'serif': [30, 66, 100], 'art': [24, 84, 120]}


def look(width):
    return {'text_dy': 0, 'max_text_width': width, 'ink_colors': TEAL, 'date_layout': 'pipe'}


def bg(n):
    return f'../bl_lily_{n}/background.mp4'


def text(t, font, size, y, i, mw=860, **k):
    return {'text': t, 'font': font, 'size': size, 'max_width': mw, 'x': 540, 'y': y, 'in': i, 'dur': 26, **k}


def div(y, i, w=260):
    return {'type': 'divider', 'width': w, 'x': 540, 'y': y, 'in': i, 'dur': 20}


FIT = {'auto_place': False, 'fit_all': True, 'sized_for_phone': True}
def as_is(i, folder, frames, trans='cut'):  # a card from the video exactly as it is: its own words and movement
    return {'id': i, 'start_frame': 0, 'end_frame': frames, 'bg_from': 0, 'transition_in': trans,
            'background_override': bg(folder), 'look': look(820), 'auto_place': False, 'slots': []}


scenes = [
    as_is('bismillah', 'bismillah', 165),
    # the rings and the couple's silhouette fill the wreath; the initials sit in the open space inside the ring,
    # the family name on the plain wash between the wreath and the roses
    {'id': 'invite', 'start_frame': 0, 'end_frame': 234, 'bg_from': 0, 'transition_in': 'cut',
     'background_override': bg('mono'), 'look': look(820), 'auto_place': False,
     'slots': [{'text': '{monogram}', 'font': 'script', 'size': 280, 'max_width': 340, 'x': 505, 'y': 730, 'in': 6,
                'dur': 34, 'reveal': 'blur', 'gold': True},
               text('{invite_hosts}', 'script', 104, 1300, 22, 900, reveal='blur'),
               text('{invite_label}', 'serif', 40, 1400, 34, 760)],
     'fit_box': [1215, 1460]},
    {'id': 'groom', 'start_frame': 0, 'end_frame': 240, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('sehra'), 'look': look(820), **FIT, 'fit_box': [1200, 1640],
     'slots': [text('{groom_name}', 'caps', 62, 1270, 14, 860, reveal='blur'),
               text('{groom_relation}', 'caps', 44, 1360, 26),
               text('{groom_parents_label}', 'serif', 50, 1430, 32),
               text('{groom_father}', 'serif', 56, 1510, 38, 880)]},
    {'id': 'bride', 'start_frame': 0, 'end_frame': 240, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('mehndi'), 'look': look(820), **FIT, 'fit_box': [1200, 1640],
     'slots': [text('{bride_name}', 'caps', 62, 1270, 14, 860, reveal='blur'),
               text('{bride_relation}', 'caps', 44, 1360, 26),
               text('{bride_parents_label}', 'serif', 50, 1430, 32),
               text('{bride_father}', 'serif', 56, 1510, 38, 880)]},
    {'id': 'event', 'repeat': 'events', 'start_frame': 0, 'end_frame': 300, 'bg_from': 0, 'transition_in': 'fade',
     'transition_between': 'fade', 'background_override': bg('nikah'), 'look': look(680), **FIT,
     'fit_box': [470, 1220],
     'event_backgrounds': {r'valima|walima|reception|dawat': {'background': bg('valima'), 'look': look(640),
                                                              'fit_box': [600, 1250]}},
     'slots': [text('{title}', 'script', 240, 590, 10, 860, reveal='blur'),
               text('{time}', 'serif', 44, 700, 22),
               text('{date}', 'caps', 60, 790, 28),
               div(860, 34),
               text('{venue}', 'script', 120, 950, 40, 860, lines=2, chars_per_line=16),
               text('{address1}', 'serif', 44, 1050, 48),
               text('{address2}', 'serif', 44, 1110, 54)]},
    as_is('welcome', 'invited', 258, 'fade'),
    as_is('presence', 'forward', 240),
    {'id': 'save', 'start_frame': 0, 'end_frame': 300, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('save'), 'look': look(860), **FIT, 'fit_box': [600, 1220],
     'slots': [text('{save_line1}', 'caps', 40, 680, 10, 700),
               text('{save_title}', 'script', 220, 800, 18, 900, reveal='blur'),
               div(900, 30),
               text('{save_days}', 'caps', 52, 980, 36, 820),
               text('{save_dates}', 'serif', 56, 1060, 44, 820)]},
]

tpl = {'name': 'bl_lily_story', 'title': 'Blue Lily Story',
       'description': 'White lilies and navy roses on a blue watercolour wash: the initials in gold rings, the groom '
                      'under a sehra, the bride with henna, each function in a lily wreath.',
       'order': -14.5, 'preview_scene': 'event', 'preview_at': 0.8, 'width': 1080, 'height': 1920,
       'fps': '30000/1001', 'background': bg('nikah'),
       'fonts': {'script': 'GreatVibes-Regular.ttf', 'caps': 'Cinzel-VF.ttf', 'serif': 'CormorantGaramond-VF.ttf'},
       'text_fade_out_frames': 16,
       'defaults': {'invite_label': 'Family Invitation', 'groom_relation': 'S/O', 'bride_relation': 'D/O',
                    'groom_parents_label': 'Mr & Mrs.', 'bride_parents_label': 'Mr & Mrs.',
                    'save_line1': 'Please', 'save_title': 'Save the Date'},
       'category': 'marriage', 'tags': ['Light', 'Floral', 'Blue', 'Photo cards'], 'music_id': 'guitar',
       'ink_colors': TEAL, 'max_text_width': 760, 'opening': 'none', 'lettering': 'traditional',
       'preview_events': ['Nikah', 'Valima'], 'scenes': scenes}
out = ROOT / 'bl_lily_story'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(tpl, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
print('wrote', out / 'template.json')

# Blue Lily Studio: the same cards in the lettering of the studio video they were made from - a bold teal brush
# script for the functions, dates and venues, tall narrow capitals for the bride's and groom's names, a fine script
# for the family name and Libre Baskerville details. An exception to the house rules (no thick script, no script
# dates), asked for to match the studio's own look.
BRUSH = {'script': [24, 100, 136], 'title': [24, 100, 136], 'brush': [18, 104, 146], 'caps': [22, 84, 120],
         'serif': [26, 70, 104], 'art': [24, 84, 120]}


def slook(width):
    return {'text_dy': 0, 'max_text_width': width, 'ink_colors': BRUSH, 'date_layout': 'stack'}


studio_scenes = [
    as_is('bismillah', 'bismillah', 165),
    {'id': 'invite', 'start_frame': 0, 'end_frame': 234, 'bg_from': 0, 'transition_in': 'cut',
     'background_override': bg('mono'), 'look': slook(860), 'auto_place': False, 'fit_box': [1200, 1470],
     'slots': [{'text': '{monogram}', 'font': 'script', 'size': 280, 'max_width': 340, 'x': 505, 'y': 730, 'in': 6,
                'dur': 34, 'reveal': 'blur', 'gold': True},
               text('{invite_hosts}', 'script', 120, 1300, 22, 940, reveal='blur', case='title'),
               text('{invite_label}', 'serif', 36, 1395, 34, 760)]},
    {'id': 'groom', 'start_frame': 0, 'end_frame': 240, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('sehra'), 'look': slook(860), **FIT, 'fit_box': [1200, 1640],
     'slots': [text('{groom_name}', 'caps', 80, 1270, 14, 880, reveal='blur'),
               text('{groom_relation}', 'caps', 56, 1360, 26),
               text('{groom_parents_label}', 'serif', 48, 1430, 32),
               text('{groom_father}', 'serif', 50, 1505, 38, 880)]},
    {'id': 'bride', 'start_frame': 0, 'end_frame': 240, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('mehndi'), 'look': slook(860), **FIT, 'fit_box': [1200, 1640],
     'slots': [text('{bride_name}', 'caps', 80, 1270, 14, 880, reveal='blur'),
               text('{bride_relation}', 'caps', 56, 1360, 26),
               text('{bride_parents_label}', 'serif', 48, 1430, 32),
               text('{bride_father}', 'serif', 50, 1505, 38, 880)]},
    {'id': 'event', 'repeat': 'events', 'start_frame': 0, 'end_frame': 300, 'bg_from': 0, 'transition_in': 'fade',
     'transition_between': 'fade', 'background_override': bg('nikah'), 'look': slook(760), **FIT,
     'fit_box': [470, 1220],
     'event_backgrounds': {r'valima|walima|reception|dawat': {'background': bg('valima'), 'look': slook(700),
                                                              'fit_box': [600, 1250]}},
     'slots': [text('{title}', 'brush', 150, 600, 10, 820, reveal='blur'),
               text('{time}', 'serif', 40, 690, 22, case='title'),
               text('{date}', 'brush', 96, 790, 28, 860, case='title'),
               text('{venue}', 'brush', 120, 930, 40, 880, case='title', lines=2, chars_per_line=16),
               text('{address1}', 'serif', 40, 1020, 48),
               text('{address2}', 'serif', 40, 1075, 54)]},
    as_is('welcome', 'invited', 258, 'fade'),
    as_is('presence', 'forward', 240),
    {'id': 'save', 'start_frame': 0, 'end_frame': 300, 'bg_from': 0, 'transition_in': 'fade',
     'background_override': bg('save'), 'look': slook(880), **FIT, 'fit_box': [600, 1220],
     'slots': [text('{save_line1}', 'serif', 36, 680, 10, 700),
               text('{save_title}', 'brush', 170, 800, 18, 940, reveal='blur'),
               text('{save_days}', 'serif', 56, 920, 36, 860),
               text('{save_dates}', 'serif', 50, 1000, 44, 820)]},
]
studio = {**tpl, 'name': 'bl_lily_studio', 'title': 'Blue Lily Studio', 'order': -14.4,
          'description': 'Blue Lily Story in bold teal brush lettering: the functions, dates and venues in a brush '
                         'script, the names in tall capitals.',
          'fonts': {'script': 'GreatVibes-Regular.ttf', 'title': 'GreatVibes-Regular.ttf',
                    'brush': 'KaushanScript-Regular.ttf', 'caps': 'Oswald-VF.ttf',
                    'serif': 'LibreBaskerville-VF.ttf'},
          'lettering': 'own', 'ink_colors': BRUSH, 'defaults': {**tpl['defaults'], 'save_line1': 'PLEASE'},
          'scenes': studio_scenes}
out = ROOT / 'bl_lily_studio'
out.mkdir(exist_ok=True)
(out / 'template.json').write_text(json.dumps(studio, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
print('wrote', out / 'template.json')
