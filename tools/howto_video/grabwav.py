import json, base64, re, sys, subprocess
src, out = sys.argv[1], sys.argv[2]
t = json.load(open(src)); s = ''.join(x.get('text', '') for x in t)
m = re.search(r'data:audio/wav;base64,([A-Za-z0-9+/=]+)', s)
open(out, 'wb').write(base64.b64decode(m.group(1)))
print(out, subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',out]).decode().strip())
