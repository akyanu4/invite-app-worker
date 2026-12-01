"""A 50 s card background from an 8 s Google Flow clip: the clip plays once (scaled to 1080x1920, 29.97 fps,
lightly sharpened, no sound), then its last frame holds with a very slow push-in for the rest.

    python tools/make_flow_bg.py clip.mp4 out_background.mp4 [seconds]
"""
import subprocess, sys

src, out = sys.argv[1], sys.argv[2]
total = float(sys.argv[3]) if len(sys.argv) > 3 else 50.05
d = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src]))
hold = total - d + 0.2
f = (f"[0:v]scale=1080:1920:flags=lanczos,fps=30000/1001,unsharp=5:5:0.6,setsar=1,split[a][b];"
     f"[b]trim=start={d - 0.12:.2f},setpts=PTS-STARTPTS,select='eq(n\\,0)',loop=-1:1,trim=duration={hold:.2f},"
     f"zoompan=z='1+0.00012*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30000/1001[h];"
     f"[a][h]concat=n=2:v=1:a=0,trim=duration={total:.2f},format=yuv420p[v]")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-filter_complex', f, '-map', '[v]', '-c:v', 'libx264',
                '-crf', '22', '-preset', 'medium', '-movflags', '+faststart', '-an', out], check=True)
print(out)
