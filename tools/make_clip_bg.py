"""Make a design background from a short animated clip (e.g. the doli with its curtains blowing):
an endless loop (the clip's end blends into its start), enlarged to 1080x1920, with a slow push-in.

    python tools/make_clip_bg.py <clip.mp4> <out background.mp4> [seconds=44.4]
"""
import subprocess, sys, tempfile, json
from pathlib import Path

src, dst = sys.argv[1], sys.argv[2]
total = float(sys.argv[3]) if len(sys.argv) > 3 else 44.4
L = float(json.loads(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", src]))["format"]["duration"])
X = 1.0  # seconds of blend where the loop joins
FPS = "30000/1001"
big = "scale=1108:1920:flags=lanczos,crop=1080:1920,unsharp=5:5:0.6"
with tempfile.TemporaryDirectory() as td:
    unit = Path(td) / "unit.mp4"
    fc = (f"[0:v]fps={FPS},{big},split=3[a][b][c];"
          f"[a]trim=start={L - X:.3f}:end={L:.3f},setpts=PTS-STARTPTS[tail];"
          f"[b]trim=end={X:.3f},setpts=PTS-STARTPTS[head];"
          f"[c]trim=start={X:.3f}:end={L - X:.3f},setpts=PTS-STARTPTS[mid];"
          f"[head][tail]blend=all_expr='A*min(T/{X},1)+B*(1-min(T/{X},1))'[join];"
          f"[join][mid]concat=n=2:v=1:a=0,format=yuv420p[u]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter_complex", fc, "-map", "[u]",
                    "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", str(unit)], check=True)
    n = round(total * 30000 / 1001)
    zoom = f"scale=w='trunc(1080*(1+0.06*n/{n})/2)*2':h=-2:eval=frame,crop=1080:1920"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(unit), "-t", f"{total:.3f}",
                    "-vf", f"{zoom},format=yuv420p", "-c:v", "libx264", "-crf", "24", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", dst], check=True)
print("wrote", dst)
