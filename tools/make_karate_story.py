"""Backgrounds for the karate birthday story (bd_karate) from three Gemini clips.

    python tools/make_karate_story.py intro.mp4 board.mp4 family.mp4 [medal.mp4]

intro: the boy bows and takes his stance (name card); board: the kick splits the board (no words, also the closing card from 5 s);
family: the family lifts him on their shoulders (host card). Clips lose their own sound. A soft dark scrim keeps lettering readable.
"""
import subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / 'worker' / 'templates' / 'bd_karate'
FPS = '30000/1001'
ENC = ['-an', '-c:v', 'libx264', '-crf', '24', '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']


def scrim(path, top=0.82, reach=0.55):
    img = Image.new('RGBA', (1080, 1920))
    for y in range(1920):
        t = max(0.0, 1 - y / (1920 * reach))
        img.paste(Image.new('RGBA', (1080, 1), (0, 0, 0, int(255 * top * t * t))), (0, y))
    img.save(path)


def run(args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + args, check=True)


def build(clips):
    OUT.mkdir(parents=True, exist_ok=True)
    c1, c2, c3 = clips[:3]; c4 = clips[3] if len(clips) > 3 else c2  # optional 4th: the medal clip (closing card)
    tmp = Path(tempfile.mkdtemp())
    sc = tmp / 'scrim.png'
    scrim(sc)
    base = f'scale=1080:1920:flags=lanczos,fps={FPS}'
    for name, src, secs, dark in (('bg_intro', c1, 8, True), ('bg_action', c2, 8, False), ('bg_family', c3, 8, True), ('bg_close', c4, 5, True)):
        out = OUT / f'{name}.mp4'
        part = out.with_suffix('.part.mp4')
        if dark:
            ss = (['-ss', '0.5'] if len(clips) > 3 else ['-ss', '5']) if name == 'bg_close' else (['-ss', '1'] if name == 'bg_family' else [])
            run(ss + ['-i', src, '-i', str(sc), '-t', str(secs), '-filter_complex', f'[0:v]{base}[v];[v][1:v]overlay,format=yuv420p[o]', '-map', '[o]'] + ENC + ['-f', 'mp4', str(part)])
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
         '-vf', f'scale=1296:2304:flags=lanczos,gblur=sigma=70,eq=brightness=-0.36:saturation=0.85,'
                f"zoompan=z='1+0.045*on/270':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s=1080x1920:fps=30,fps={FPS},format=yuv420p"] + ENC + ['-f', 'mp4', str(part)])
    part.rename(out)
    print('wrote', out.name, out.stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    build(sys.argv[1:5])
