"""Card Story backgrounds: turn the four 8-second Flow clips of one invitation card (720x1280, 24 fps) into three
long 1080x1920 backgrounds the worker can play a whole video on.

  <prefix>_open   bow push-in (4 s) -> the card opens (8 s) -> the open card breathes: its last 3 s play forward and
                  back, over and over, so the blank panel stays alive for as long as the words need
  <prefix>_panel  close-up of the blank panel with sparkles and petals, played forward then back (twice)
  <prefix>_stand  the second card slides in and stands up (8 s), then its calm last 2.5 s forward and back

    python tools/make_card_clips.py lav worker/templates bow.mp4 opening.mp4 display.mp4 sliding.mp4
"""
import subprocess, sys
from pathlib import Path

prefix, root = sys.argv[1], Path(sys.argv[2])
bow, opening, display, sliding = sys.argv[3:7]


def run(inputs, graph, out):
    tmp = out.with_name(out.stem + '.tmp.mp4')
    cmd = ['ffmpeg', '-v', 'error', '-y']
    for i in inputs:
        cmd += ['-i', i]
    cmd += ['-filter_complex', graph, '-map', '[v]', '-an', '-c:v', 'libx264', '-crf', '22', '-preset', 'veryfast',
            '-g', '30', '-pix_fmt', 'yuv420p', str(tmp)]
    subprocess.run(cmd, check=True)
    tmp.rename(out)
    print(out, round(out.stat().st_size / 1e6, 1), 'MB')


TAIL = ',scale=1080:1920:flags=lanczos,unsharp=5:5:0.5,fps=30000/1001,format=yuv420p[v]'


def pingpong(src, a, b, label, times):
    """a..b seconds of input src, forward then back, `times` pairs; returns graph text, output labels"""
    g = f'[{src}:v]trim={a}:{b},setpts=PTS-STARTPTS,fps=24,split=2[{label}f][{label}r0];[{label}r0]reverse[{label}r];'
    return g, [f'{label}f', f'{label}r']


def build(name, graph, inputs):
    out = root / f'{prefix}_{name}' / 'background.mp4'
    out.parent.mkdir(parents=True, exist_ok=True)
    run(inputs, graph, out)


# open: bow 0-4 s, opening 0-8 s, then the open card's 5-8 s forward/back four times
g = ('[0:v]trim=0:4,setpts=PTS-STARTPTS,fps=24[a];[1:v]fps=24,split=2[b][t0];'
     '[t0]trim=5:8,setpts=PTS-STARTPTS,split=4[t1][t2][t3][t4];[t2]reverse[t2r];[t4]reverse[t4r];'
     '[a][b][t1][t2r][t3][t4r]concat=n=6:v=1:a=0' + TAIL)
build('open', g, [bow, opening])

# panel: close-up forward, back, forward, back
g = ('[0:v]fps=24,split=4[p1][p2][p3][p4];[p2]reverse[p2r];[p4]reverse[p4r];'
     '[p1][p2r][p3][p4r]concat=n=4:v=1:a=0' + TAIL)
build('panel', g, [display])

# stand: the whole slide-in and stand-up, then the calm last 2.5 s forward and back three times
g = ('[0:v]fps=24,split=2[s][t0];[t0]trim=5.5:8,setpts=PTS-STARTPTS,split=4[u1][u2][u3][u4];[u2]reverse[u2r];'
     '[u4]reverse[u4r];[s][u1][u2r][u3][u4r]concat=n=5:v=1:a=0' + TAIL)
build('stand', g, [sliding])
