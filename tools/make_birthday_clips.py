"""Turns Google Flow / Gemini birthday clips (720x1280, 10 s) into 40 s seamless backgrounds, 1080x1920 at 29.97 fps.

The clip plays forward then backward (and again), so gentle motion (balloons bobbing, petals falling, light sweeping)
never jumps and nothing is cross-faded into a ghost image.

    python tools/make_birthday_clips.py bd_animals /path/clip.mp4  [more: name path ...]
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'worker' / 'templates'
PASSES = 2  # 2 x (10 s forward + 10 s back) = 40 s, longer than the 37 s a video needs


def build(name, src):
    """One loop unit = the clip played forward then backward (no cross-fade, so nothing is ever doubled); the unit is
    repeated without re-encoding. Slow bobbing and drifting motion reads naturally both ways."""
    out = ROOT / name / 'background.mp4'
    out.parent.mkdir(parents=True, exist_ok=True)
    unit, tmp = out.with_suffix('.unit.mp4'), out.with_suffix('.part.mp4')
    fc = ("[0:v]fps=24,split=2[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0,"
          "scale=1080:1920:flags=lanczos,unsharp=5:5:0.5,fps=30000/1001,format=yuv420p[v]")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-filter_complex', fc, '-map', '[v]', '-an', '-c:v', 'libx264',
                    '-crf', '22', '-preset', 'veryfast', '-g', '30', '-pix_fmt', 'yuv420p', '-f', 'mp4', str(unit)], check=True)
    lst = out.with_suffix('.txt')
    lst.write_text(''.join(f"file '{unit.name}'\n" for _ in range(PASSES)))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy',
                    '-movflags', '+faststart', '-f', 'mp4', str(tmp)], check=True)
    tmp.rename(out)
    unit.unlink(); lst.unlink()
    print('wrote', out, out.stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    a = sys.argv[1:]
    for i in range(0, len(a), 2):
        build(a[i], a[i + 1])
