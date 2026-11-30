"""Quick Invitations how-to video: 1080x1920, 30 fps. The phone recording (record.js) in a rounded frame on a maroon
background with a gold title strip, Roman Urdu captions under it, an opening card (2.5 s) and a closing card (4 s).
Sound: the narration (voice.wav, already laid out on the narration clock) with soft guitar about 22 dB under it.
    python3 compose.py [times.json] [voice.wav]   -> out/Quick_Invitations_How_To.mp4"""
import bisect, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
OPEN, CLOSE = 2.5, 4.0
MAROON, DEEP, GOLD, CREAM = (107, 30, 43), (58, 14, 22), (201, 162, 75), (250, 240, 222)
PB, SW, SH = 14, 644, 1392
PW, PH = SW + 2 * PB, SH + 2 * PB
PX, PY = (W - PW) // 2, 150
SX, SY = PX + PB, PY + PB
F = lambda n, s: ImageFont.truetype(os.path.join(HERE, 'fonts', n), s)

times = json.load(open(os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else 'times.json')))
voice = os.path.join(HERE, sys.argv[2] if len(sys.argv) > 2 else 'voice.wav')
rec = json.load(open(os.path.join(HERE, 'rec', 'timeline.json')))
frames = rec['frames']; ftimes = [f[1] for f in frames]
caps = [[c.strip() for c in l.split('|')] for l in open(os.path.join(HERE, 'captions_roman.txt'), encoding='utf-8').read().strip().split('\n')]


def background(phone=True):
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    k = np.clip(np.hypot((xs - W / 2) / W, (ys - H * 0.42) / H) * 1.6, 0, 1)[..., None]
    img = np.array(MAROON, np.float32) * (1 - k) + np.array(DEEP, np.float32) * k
    rng = np.random.default_rng(4)
    img += rng.normal(0, 2.2, (H, W, 1))
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    t = 'Quick Invitations  ·  App kaise use karein'
    f = F('Marcellus_400Regular.ttf', 44)
    w = d.textlength(t, font=f); d.text(((W - w) / 2, 52), t, font=f, fill=CREAM)
    d.line([(W / 2 - 170, 118), (W / 2 + 170, 118)], fill=GOLD, width=3)
    if not phone:
        return im
    # the phone: shadow, bezel
    sh = Image.new('L', (W, H), 0); ImageDraw.Draw(sh).rounded_rectangle((PX + 6, PY + 18, PX + PW + 6, PY + PH + 18), 58, fill=150)
    im = Image.composite(Image.new('RGB', (W, H), (20, 6, 10)), im, sh.filter(ImageFilter.GaussianBlur(22)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((PX, PY, PX + PW, PY + PH), 56, fill=(24, 18, 20), outline=GOLD, width=3)
    return im


BG = background()
MASK = Image.new('L', (SW, SH), 0); ImageDraw.Draw(MASK).rounded_rectangle((0, 0, SW - 1, SH - 1), 44, fill=255)


def caption_at(t):
    for i, (a, b) in enumerate(times):
        if a <= t < b + 0.45:
            parts = caps[i]; L = sum(len(p) for p in parts); acc = 0
            for p in parts:
                acc += len(p)
                if t < a + (b - a) * acc / L or p is parts[-1]:
                    return p
    return ''


def wrap(d, text, f, maxw):
    words, lines, cur = text.split(), [], ''
    for w in words:
        if cur and d.textlength(cur + ' ' + w, font=f) > maxw:
            lines.append(cur); cur = w
        else:
            cur = (cur + ' ' + w).strip()
    return lines + ([cur] if cur else [])


CF = F('Figtree_700Bold.ttf', 46)


def draw_caption(im, text):
    if not text:
        return
    d = ImageDraw.Draw(im)
    lines = wrap(d, text, CF, W - 120)
    y0 = PY + PH + 40 + (2 - min(2, len(lines))) * 30
    for k, ln in enumerate(lines[:3]):
        w = d.textlength(ln, font=CF)
        d.text(((W - w) / 2, y0 + k * 62), ln, font=CF, fill=CREAM, stroke_width=3, stroke_fill=(40, 8, 14))


def frame_for(t):
    """The phone frame shown at narration time t: the line's own recording, held between lines."""
    i = max(0, bisect.bisect_right([a for a, _ in times], t) - 1)
    a, b = times[i]
    seg = rec['timeline'][i]
    wall = seg['wall'] + min(t, b) - a
    k = max(0, bisect.bisect_right(ftimes, wall) - 1)
    return frames[k][0]


def card(title, sub, url=None):
    im = background(phone=False)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 135), fill=None)
    ov = Image.new('RGB', (W, H), DEEP); im = Image.blend(im, ov, 0.35); d = ImageDraw.Draw(im)
    f1, f2 = F('Marcellus_400Regular.ttf', 92), F('Figtree_600SemiBold.ttf', 46)
    for k, (t, f, c, y) in enumerate([(title, f1, CREAM, 760), (sub, f2, GOLD, 900)] + ([(url, f2, CREAM, 1010)] if url else [])):
        w = d.textlength(t, font=f); d.text(((W - w) / 2, y), t, font=f, fill=c)
    d.line([(W / 2 - 160, 880), (W / 2 + 160, 880)], fill=GOLD, width=3)
    return im


def main():
    end = times[-1][1] + 0.6
    total = OPEN + end + CLOSE
    out = os.path.join(HERE, 'out', 'video_only.mp4')
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                          '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    c_open = card('Quick Invitations', 'App kaise use karein')
    c_close = card('Quick Invitations', 'Aap ki khushiyon ka pehla paigham', 'quickinvitations.vercel.app')
    cache = {}
    n = int(round(total * FPS))
    for fno in range(n):
        T = fno / FPS
        t = T - OPEN
        if t < 0:
            im = c_open
            if T > OPEN - 0.5:  # fade into the first phone frame
                im = Image.blend(c_open, compose_at(0, cache), (T - (OPEN - 0.5)) / 0.5)
        elif t > end:
            u = min(1.0, (t - end) / 0.6)
            im = Image.blend(compose_at(end, cache), c_close, u)
        else:
            im = compose_at(t, cache)
        p.stdin.write(im.tobytes())
    p.stdin.close(); p.wait()
    # sound: narration delayed by the opening card, guitar under it, fade in/out
    mus = '/home/claude/invite-app-worker/worker/music/guitar.m4a'
    final = os.path.join(HERE, 'out', 'Quick_Invitations_How_To.mp4')
    ms = int(OPEN * 1000)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-i', voice, '-stream_loop', '-1', '-i', mus, '-filter_complex',
                    f'[1:a]adelay={ms}|{ms},highpass=f=70,acompressor=threshold=-20dB:ratio=2.5,apad[v];'
                    f'[2:a]volume=-22dB,afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[m];'
                    f'[v][m]amix=inputs=2:normalize=0:duration=first,atrim=0:{total:.2f},loudnorm=I=-14:TP=-1.5[a]',
                    '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart',
                    '-t', f'{total:.2f}', final], check=True)
    print('wrote', final, round(total, 1), 's')


def compose_at(t, cache):
    f = frame_for(t)
    if f not in cache:
        if len(cache) > 40:
            cache.clear()
        ph = Image.open(os.path.join(HERE, 'rec', 'frames', f)).convert('RGB').resize((SW, SH), Image.LANCZOS)
        cache[f] = ph
    im = BG.copy()
    im.paste(cache[f], (SX, SY), MASK)
    draw_caption(im, caption_at(t))
    return im


if __name__ == '__main__':
    main()
