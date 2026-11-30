"""Stand-in for the Quick Invitations server, so the real web app can be recorded with sample data.
    python3 server.py 8790
Serves the web build (/tmp/qi_dist), the sample media (./media) and answers /api/* calls."""
import json, sys, time, re, os, mimetypes
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

HERE = Path(__file__).parent
DIST = Path('/tmp/qi_dist')
live = json.load(open(HERE / 'catalog_live.json'))
pick = set(json.load(open(HERE / 'pick.json')))
cats = json.load(open('/home/claude/invite-app-worker/worker/categories.json'))['categories']
ORDERS = {}


def catalog():
    ts = []
    for t in live['templates']:
        if t['id'] in pick and (HERE / 'media' / f"{t['id']}.jpg").exists():
            t = dict(t, preview_url=f"/media/{t['id']}.jpg", preview_video_url=f"/media/{t['id']}.mp4",
                     sample_video_url='/media/result.mp4')
            ts.append(t)
    music = [dict(m, url='/media/music.m4a') for m in live['music']]
    return {'categories': cats, 'templates': ts, 'music': music}


def order_view(o):
    age = time.time() - o['t0']
    o = dict(o)
    if age < 1.5:
        o['status'], o['queue_position'] = 'queued', 1
    elif age < 3.5:
        o['status'] = 'rendering'
    else:
        o['status'], o['preview_url'] = 'ready', '/media/result.mp4'
    if o.get('utr') and time.time() - o['utr_t'] > 1:
        o['pay_status'], o['final_url'] = 'paid', '/media/result.mp4'
    o.pop('t0', None); o.pop('utr_t', None)
    return o


class H(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            return json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            return {}

    def do_POST(self):
        p = self.path.split('?')[0]
        x = self.body()
        if p == '/api/orders':
            oid = 'inv' + str(int(time.time() * 1000))[-10:]
            ORDERS[oid] = {'id': oid, 'category': x.get('category'), 'template': x.get('template'), 'status': 'queued',
                           'price': 200, 'pay_status': 'unpaid', 'created_at': time.strftime('%Y-%m-%dT%H:%M:%SZ'),
                           't0': time.time()}
            return self.send_json({'order': order_view(ORDERS[oid])})
        m = re.match(r'/api/orders/([^/]+)/(utr|promo)$', p)
        if m and m.group(1) in ORDERS:
            o = ORDERS[m.group(1)]
            if m.group(2) == 'utr':
                o.update(utr=x.get('utr'), utr_t=time.time(), pay_status='submitted')
            return self.send_json({'order': order_view(o)})
        return self.send_json({'error': 'Not available in this preview.'}, 400)

    def do_GET(self):
        p = self.path.split('?')[0]
        if p == '/api/config':
            return self.send_json({'prices': {'customer': 200, 'shop': 50},
                                   'upi': {'vpa': 'pay@quickinvitations', 'name': 'Quick Invitations'}})
        if p == '/api/catalog':
            return self.send_json(catalog())
        if p.startswith('/api/auth/me'):
            return self.send_json({'error': 'Sign in'}, 401)
        m = re.match(r'/api/orders/([^/]+)/qr$', p)
        if m:
            return self.file(HERE / 'media' / 'qr.png')
        m = re.match(r'/api/orders/([^/]+)$', p)
        if m and m.group(1) in ORDERS:
            return self.send_json({'order': order_view(ORDERS[m.group(1)])})
        if p.startswith('/api/'):
            return self.send_json({'error': 'not found'}, 404)
        if p.startswith('/media/'):
            return self.file(HERE / 'media' / p[7:])
        f = DIST / p.lstrip('/')
        if f.is_file():
            return self.file(f)
        return self.file(DIST / 'index.html')

    def file(self, f):
        if not f.is_file():
            self.send_response(404); self.end_headers(); return
        data = f.read_bytes()
        rng = self.headers.get('Range')
        ctype = mimetypes.guess_type(str(f))[0] or 'application/octet-stream'
        if rng and (m := re.match(r'bytes=(\d+)-(\d*)', rng)):
            a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else len(data) - 1
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {a}-{b}/{len(data)}')
            data = data[a:b + 1]
        else:
            self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8790), H).serve_forever()
