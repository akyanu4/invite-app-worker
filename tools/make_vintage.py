"""Vintage Story: warm sepia, aged-paper versions of the family and event paintings, the date shown as a block
(big day | time), and the "card in a palace hall" opening.

    python tools/make_vintage.py
"""
import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
SCENES = ['il_floral_arch', 'il_nikah_family', 'il_haldi_family', 'il_couple_chairs', 'il_reception_suit',
          'il_blush_florals', 'il_dholak_geet', 'il_mehndi_sofa', 'il_valima_hall', 'il_rukhsati_doli',
          'il_baraat_entrance', 'il_ivory_frame', 'il_royal_doors', 'il_rose_courtyard']
# warm sepia: lower saturation, browns in the shadows, a soft vignette and a little grain
GRADE = ("eq=saturation=0.55:contrast=1.04:brightness=0.01,"
         "colorchannelmixer=rr=0.95:rg=0.06:rb=0.0:gr=0.04:gg=0.9:gb=0.04:br=0.02:bg=0.08:bb=0.74,"
         "vignette=PI/5,noise=alls=5:allf=t")
INK = {'script': [104, 52, 34], 'caps': [92, 62, 38], 'serif': [84, 56, 38], 'art': [140, 104, 56]}

for n in SCENES:
    src = ROOT / n / 'background.mp4'
    out = ROOT / ('vt_' + n[3:]) / 'background.mp4'
    if out.exists() and out.stat().st_mtime > src.stat().st_mtime:
        continue
    out.parent.mkdir(exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), '-vf', GRADE, '-c:v', 'libx264', '-crf', '25',
                    '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', str(out)], check=True)
    print('graded', n)


def vt(path):
    p = path.replace('../il_', '../vt_')
    return p if (ROOT / p.replace('../', '')).exists() else path


t = json.loads((ROOT / 'il_story_family' / 'template.json').read_text(encoding='utf-8'))
for sc in t['scenes']:
    if sc.get('background_override'):
        sc['background_override'] = vt(sc['background_override'])
    if isinstance(sc.get('look'), dict) and sc['look'].get('ink_colors'):
        sc['look']['ink_colors'] = INK
    for ev in (sc.get('event_backgrounds') or {}).values():
        if isinstance(ev, dict):
            ev['background'] = vt(ev['background'])
            if isinstance(ev.get('look'), dict) and ev['look'].get('ink_colors'):
                ev['look']['ink_colors'] = INK
t.update(name='vt_story_family', title='Vintage Family Story', order=-25.5,
         description='Warm sepia paintings like an old album: the elders at the nikah, haldi, hugs at the Valima '
                     'and the family together, with the date set large beside the time.',
         background=vt(t['background']), ink_colors=INK, date_layout='split', opening='hallcard', font_set=3,
         preview_events=['Nikah Ceremony', 'Haldi', 'Valima'])
t['tags'] = sorted(set(t.get('tags', [])) | {'Vintage'})
(ROOT / 'vt_story_family').mkdir(exist_ok=True)
(ROOT / 'vt_story_family' / 'template.json').write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding='utf-8')
print('wrote vt_story_family')
