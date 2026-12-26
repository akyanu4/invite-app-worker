"""Backgrounds for a sport birthday story (bd_<sport>) from three Gemini clips (same recipe as bd_karate).

    python tools/make_sport_story.py <sport> intro.mp4 action.mp4 family.mp4 [close.mp4]

intro: the boy bows and takes his stance (name card); board: the kick splits the board (no words, also the closing card from 5 s);
family: the family lifts him on their shoulders (host card). Clips lose their own sound. A soft dark scrim keeps lettering readable.
"""
import os, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
OUT = None
FPS = '30000/1001'
# per-sport options (environment): INTRO_FLIP=1 puts the dark scrim at the bottom of the opening card (boy large in frame),
# ACT_SS / CLOSE_SS / FAM_SS / STILL_AT are start times in seconds, FAM_SLOW stretches the family clip (2 = half speed), FAM_LEN its source seconds
OPT = lambda k, d: float(os.environ.get(k, d))
ENC = ['-an', '-c:v', 'libx264', '-crf', '24', '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']


def scrim(path, top=0.82, reach=0.55, flip=False, power=2):
    img = Image.new('RGBA', (1080, 1920))
    for y in range(1920):
        t = max(0.0, 1 - (1919 - y if flip else y) / (1920 * reach))
        img.paste(Image.new('RGBA', (1080, 1), (0, 0, 0, int(255 * top * t ** power))), (0, y))
    img.save(path)


def run(args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + args, check=True)


def build(clips):
    OUT.mkdir(parents=True, exist_ok=True)
    c1, c2, c3 = clips[:3]; c4 = clips[3] if len(clips) > 3 else c2  # optional 4th: the medal clip (closing card)
    tmp = Path(tempfile.mkdtemp())
    scrims = {'bg_intro': tmp / 's_intro.png', 'bg_family': tmp / 's_family.png', 'bg_close': tmp / 's_close.png'}
    if os.environ.get('INTRO_FLIP') == '1':
        scrim(scrims['bg_intro'], 0.95, 0.6, flip=True, power=1)  # bright court at the bottom must go dark enough for light lettering
    else:
        scrim(scrims['bg_intro'], 0.97, 0.8, power=1)  # a bright sky must go dark enough for light lettering
    scrim(scrims['bg_family'], 0.85, 0.4, flip=os.environ.get('FAM_TOP') != '1')  # family card: words at the bottom (FAM_TOP=1: at the top), faces stay clear
    scrim(scrims['bg_close'], flip=os.environ.get('CLOSE_FLIP') == '1')  # CLOSE_FLIP=1: closing words at the bottom
    base = f'scale=1080:1920:flags=lanczos,fps={FPS}'
    slow = OPT('FAM_SLOW', 1)
    for name, src, secs, dark in (('bg_intro', c1, 8, True), ('bg_action', c2, 8, False), ('bg_family', c3, 8, True), ('bg_close', c4, 5, True)):
        out = OUT / f'{name}.mp4'
        part = out.with_suffix('.part.mp4')
        # a clip that ends a moment early holds its last picture instead of leaving the card short
        pad = ',tpad=stop_mode=clone:stop_duration=2'
        if dark:
            if name == 'bg_close':
                ss = ['-ss', str(OPT('CLOSE_SS', 0.5 if len(clips) > 3 else 5))]
            elif name == 'bg_family':
                ss = ['-ss', str(OPT('FAM_SS', 1))]
            else:
                ss = []
            vf = f'scale=1080:1920:flags=lanczos' + (f',setpts={slow}*PTS' if name == 'bg_family' and slow != 1 else '') + f',fps={FPS}' + pad
            run(ss + ['-i', src, '-i', str(scrims[name]), '-t', str(secs), '-filter_complex', f'[0:v]{vf}[v];[v][1:v]overlay,format=yuv420p[o]', '-map', '[o]'] + ENC + ['-f', 'mp4', str(part)])
        else:  # the action clip: the shot itself, no words on this card
            run(['-ss', str(OPT('ACT_SS', 0.5)), '-i', src, '-t', str(secs), '-vf', base + pad + ',format=yuv420p'] + ENC + ['-f', 'mp4', str(part)])
        part.rename(out)
        print('wrote', out.name, out.stat().st_size // 1024, 'KB')
    # event card: a soft, dark, slowly drifting still of the winning moment
    still = tmp / 'still.png'
    run(['-ss', str(OPT('STILL_AT', 8)), '-i', c3, '-frames:v', '1', str(still)])
    out = OUT / 'bg_event.mp4'
    part = out.with_suffix('.part.mp4')
    run(['-loop', '1', '-framerate', '30', '-i', str(still), '-t', '9',
         '-vf', f'scale=1296:2304:flags=lanczos,gblur=sigma=260:steps=3,eq=contrast=0.5:brightness=-0.22,'
                f"zoompan=z='1+0.045*on/270':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s=1080x1920:fps=30,fps={FPS},format=yuv420p"] + ENC + ['-f', 'mp4', str(part)])
    part.rename(out)
    print('wrote', out.name, out.stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    OUT = ROOT / ('bd_' + sys.argv[1])
    build(sys.argv[2:6])
