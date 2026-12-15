"""Copy every Cloudinary file to a Cloudflare R2 bucket (a backup). It NEVER deletes anything.

Run on the PC (the folder that has .env):
    .venv\\Scripts\\python backup_to_r2.py --dry-run     # only counts files and sizes
    .venv\\Scripts\\python backup_to_r2.py               # copies; safe to stop and run again (skips what is already there)

.env needs: CLOUDINARY_URL, R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET
"""
import os, sys, json, time, urllib.request
from dotenv import load_dotenv
load_dotenv()
import cloudinary, cloudinary.api

DRY = '--dry-run' in sys.argv
LIMIT = int(sys.argv[sys.argv.index('--limit') + 1]) if '--limit' in sys.argv else 0   # copy only the first N (for a test)
TYPES = ['image', 'video', 'raw']


def r2():
    import boto3
    for k in ('R2_ACCOUNT_ID', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY', 'R2_BUCKET'):
        if not os.environ.get(k):
            sys.exit(f'Missing {k} in .env')
    return boto3.client('s3', endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'], aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'], region_name='auto')


def listing():
    for rt in TYPES:
        cur = None
        while True:
            r = cloudinary.api.resources(resource_type=rt, type='upload', max_results=500, next_cursor=cur)
            for a in r.get('resources', []):
                yield rt, a
            cur = r.get('next_cursor')
            if not cur: break


def key_of(rt, a):
    ext = a.get('format')
    pid = a['public_id']
    return f"{rt}/{pid}" + (f".{ext}" if ext and rt != 'raw' else '')


items = []
for rt, a in listing():
    items.append((rt, a))
tot = sum(a.get('bytes', 0) for _, a in items)
print(f"{len(items)} files, {tot / 1e9:.2f} GB")
for rt in TYPES:
    s = [a for t, a in items if t == rt]
    print(f"  {rt}: {len(s)} files, {sum(x.get('bytes', 0) for x in s) / 1e9:.2f} GB")
if DRY:
    sys.exit(0)

s3 = r2(); done = skipped = failed = 0; manifest = []
for rt, a in items:
    if LIMIT and done >= LIMIT: break
    k = key_of(rt, a); size = a.get('bytes', 0)
    try:
        try:
            if s3.head_object(Bucket=os.environ['R2_BUCKET'], Key=k)['ContentLength'] == size:
                skipped += 1; manifest.append(dict(key=k, bytes=size, public_id=a['public_id'], type=rt)); continue
        except Exception:
            pass
        tmp = 'r2_tmp.bin'
        urllib.request.urlretrieve(a['secure_url'], tmp)
        s3.upload_file(tmp, os.environ['R2_BUCKET'], k)
        os.remove(tmp)
        done += 1; manifest.append(dict(key=k, bytes=size, public_id=a['public_id'], type=rt))
        if done % 20 == 0: print(f"copied {done}, skipped {skipped}, failed {failed}")
    except Exception as e:
        failed += 1; print('FAILED', k, str(e)[:120])
json.dump(manifest, open('r2_backup_manifest.json', 'w'), indent=1)
print(f"Done: copied {done}, already there {skipped}, failed {failed}. Manifest: r2_backup_manifest.json")
