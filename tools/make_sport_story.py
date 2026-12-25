"""Backgrounds for a sport birthday story (bd_<sport>) from three Gemini clips (same recipe as bd_karate).

    python tools/make_sport_story.py <sport> intro.mp4 action.mp4 family.mp4 [close.mp4]

intro: the boy bows and takes his stance (name card); board: the kick splits the board (no words, also the closing card from 5 s);
family: the family lifts him on their shoulders (host card). Clips lose their own sound. A soft dark scrim keeps lettering readable.
"""
import subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
OUT = None
FPS = '30000/1001'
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
    scrim(scrims['bg_intro'], 0.97, 0.8, power=1)  # a bright sky must go dark enough for light lettering
    scrim(scrims['bg_family'], 0.85, 0.4, flip=True)  # family card: words at the bottom, faces stay clear
    scrim(scrims['bg_close'])
    base = f'scale=1080:1920:flags=lanczos,fps={FPS}'
    for name, src, secs, dark in (('bg_intro', c1, 8, True), ('bg_action', c2, 8, False), ('bg_family', c3, 8, True), ('bg_close', c4, 5, True)):
        out = OUT / f'{name}.mp4'
        part = out.with_suffix('.part.mp4')
        if dark:
            ss = (['-ss', '0.5'] if len(clips) > 3 else ['-ss', '5']) if name == 'bg_close' else (['-ss', '1'] if name == 'bg_family' else [])
            run(ss + ['-i', src, '-i', str(scrims[name]), '-t', str(secs), '-filter_complex', f'[0:v]{base}[v];[v][1:v]overlay,format=yuv420p[o]', '-map', '[o]'] + ENC + ['-f', 'mp4', str(part)])
        else:  # the kick clip (10 s): the run-up, the strike and the board splitting
            run(['-ss', '0.5', '-i', src, '-t', str(secs), '-vf', base + ',format=yuv420p'] + ENC + ['-f', 'mp4', str(part)])
        part.rename(out)
        print('wrote', out.name, out.stat().st_size // 1024, 'KB')
    # event card: a soft, dark, slowly drifting still of the winning moment
    still = tmp / 'still.png'
    run(['-ss', '8', '-i', c3, '-frames:v', '1', str(still)])
    out = OUT / 'bg_event.mp4'
    part = out.with_suffix('.part.mp4')
    run(['-loop', '1', '-framerate', '30', '-i', str(still), '-t', '9',
         '-vf', f'scale=1296:2304:flags=lanczos,gblur=sigma=70,eq=brightness=-0.24:saturation=0.85,'
                f"zoompan=z='1+0.045*on/270':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s=1080x1920:fps=30,fps={FPS},format=yuv420p"] + ENC + ['-f', 'mp4', str(part)])
    part.rename(out)
    print('wrote', out.name, out.stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    OUT = ROOT / ('bd_' + sys.argv[1])
    build(sys.argv[2:6])
