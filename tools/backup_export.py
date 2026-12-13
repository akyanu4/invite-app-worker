"""Backup the things that exist only on the video PC: style codes, music list, design templates (json only), featured list.
Writes one zip you can keep elsewhere (another drive or cloud folder).   python tools/backup_export.py [out_dir]
The design background clips are big and rebuildable from tools/; this keeps the small files that cannot be rebuilt."""
import sys, time, zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent / 'worker'
out = Path(sys.argv[1] if len(sys.argv) > 1 else '.') / f"invite-backup-{time.strftime('%Y%m%d')}.zip"
keep = ['style_codes.json', 'featured.json', '.env.example', 'music/music.json']
n = 0
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in keep:
        p = root / f
        if p.exists():
            z.write(p, f); n += 1
    for p in sorted((root / 'templates').glob('*/template.json')):
        z.write(p, p.relative_to(root).as_posix()); n += 1
print(f'wrote {out} with {n} files')
