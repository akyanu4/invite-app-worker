"""One-time: move finished customer videos that are still on this PC to R2 (nothing is downloaded from Cloudinary).

    .venv\\Scripts\\python move_orders_to_r2.py inv_Ia6Cr5NLJ2DWlfyg inv_C0uSF0nv2HFrXrg2 ...
    .venv\\Scripts\\python move_orders_to_r2.py --today          # every order file in output\\held made today

For each order it uploads output\\held\\<id>.mp4 (or output\\<id>.mp4) to R2 and then changes only the order's
full-video address in the app. The status is not changed and no e-mail is sent. Nothing is deleted anywhere.
"""
import os, sys, json, time, secrets, urllib.request
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
import boto3

OUT = Path(__file__).resolve().parent / "output"
base = os.environ.get("INVITE_CLOUDINARY_FOLDER", "invites").strip("/")
pub = os.environ["R2_PUBLIC_URL"].rstrip("/")
s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                  aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")


def post(path, data):
    req = urllib.request.Request(os.environ["INVITE_API_URL"].rstrip("/") + path, data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "invite-worker",
                                          "Authorization": "Bearer " + os.environ["WORKER_SECRET"].strip()})
    with urllib.request.urlopen(req, timeout=60) as fh:
        return json.loads(fh.read().decode() or "{}")


ids = [a for a in sys.argv[1:] if a.startswith("inv_")]
if "--today" in sys.argv:
    day = time.strftime("%Y-%m-%d")
    for d in (OUT / "held", OUT):
        for f in d.glob("inv_*.mp4"):
            if time.strftime("%Y-%m-%d", time.localtime(f.stat().st_mtime)) == day and "_preview" not in f.name:
                ids.append(f.stem)
for oid in dict.fromkeys(ids):
    f = next((p for p in (OUT / "held" / f"{oid}.mp4", OUT / f"{oid}.mp4") if p.exists()), None)
    if not f:
        print("not on this PC, skipped:", oid)
        continue
    key = f"{base}/final/{oid}-{secrets.token_hex(12)}.mp4"
    s3.upload_file(str(f), os.environ["R2_BUCKET"], key, ExtraArgs={"ContentType": "video/mp4", "CacheControl": "public, max-age=600"})
    post("/api/worker/relink", {"id": oid, "final_url": f"{pub}/{key}"})
    print("moved to R2:", oid, f"({f.stat().st_size / 1e6:.1f} MB)")
print("done")
