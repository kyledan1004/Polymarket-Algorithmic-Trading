import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from . import store
from .live import Engine


def serve(config):
    store.initialize()
    engine = Engine(config)
    engine.start()
    static = store.ROOT/'web'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if args and str(args[1] if len(args)>1 else '') not in ('200','304'):
                super().log_message(fmt, *args)

        def send(self, value, status=200, kind='application/json; charset=utf-8'):
            body = value if isinstance(value, bytes) else json.dumps(value, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get('Host') in (f'127.0.0.1:{config["port"]}', f'localhost:{config["port"]}')

        def do_GET(self):
            if not self.valid_host():
                return self.send({'error':'Local host required'},403)
            try:
                path = urlparse(self.path)
                query = parse_qs(path.query)
                if path.path == '/api/status':
                    return self.send(engine.snapshot())
                if path.path == '/api/report':
                    with engine.lock:
                        return self.send(engine.report)
                if path.path == '/api/audits':
                    asset = query.get('asset',['japan225'])[0]
                    if asset not in config['assets']:
                        raise ValueError('Unknown asset')
                    report = engine.report
                    rows = []
                    if report:
                        file = store.ROOT/'reports'/'runs'/report['run_id']/(asset+'-audit.jsonl')
                        rows = [json.loads(line) for line in file.read_text().splitlines() if line]
                    return self.send(rows)
                if path.path == '/api/markets':
                    asset = query.get('asset',['japan225'])[0]
                    if asset not in config['assets']:
                        raise ValueError('Unknown asset')
                    fields = ('slug','asset','start','end','opening','final','outcome','resolution_status','flags','raw_id','received','source')
                    return self.send([{k:m[k] for k in fields} for m in reversed(store.markets(asset))][:500])
                if path.path == '/api/history':
                    slug = query.get('slug',[''])[0]
                    m = store.get_market(slug)
                    if not m:
                        return self.send({'error':'Market not found'},404)
                    return self.send({'market':m, 'Up':store.points(slug), 'Down':store.points(slug,'Down'), 'books':store.books(slug)})
                if path.path == '/api/raw':
                    raw_id = int(query.get('id',['0'])[0])
                    with store.connect() as db:
                        row = db.execute('SELECT * FROM raw_responses WHERE id=?',(raw_id,)).fetchone()
                    return self.send(dict(row) if row else {'error':'Source not found'},200 if row else 404)
                files = {'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
                if path.path in files:
                    f = static/files[path.path]
                    kind = 'text/javascript' if f.suffix == '.js' else mimetypes.guess_type(f.name)[0]
                    return self.send(f.read_bytes(), kind=kind+'; charset=utf-8')
                self.send({'error':'Not found'},404)
            except (ValueError, KeyError) as exc:
                self.send({'error':str(exc)},400)
            except Exception as exc:
                self.send({'error':type(exc).__name__+': '+str(exc)},500)

        def do_POST(self):
            origin = self.headers.get('Origin')
            allowed = (f'http://127.0.0.1:{config["port"]}', f'http://localhost:{config["port"]}')
            if not self.valid_host() or origin not in allowed or self.headers.get('Content-Type') != 'application/json':
                return self.send({'error':'Same-origin JSON request required'},403)
            try:
                size = int(self.headers.get('Content-Length','0'))
                if not 0 < size <= 4096:
                    raise ValueError('Invalid request size')
                body = json.loads(self.rfile.read(size))
                if self.path == '/api/heartbeat':
                    engine.heartbeat(body.get('active',False))
                    return self.send({'ok':True})
                if self.path == '/api/job':
                    ok = engine.start_job(body.get('name'))
                    return self.send({'started':ok},202 if ok else 409)
                self.send({'error':'Not found'},404)
            except (ValueError, TypeError) as exc:
                self.send({'error':str(exc)},400)

    server = ThreadingHTTPServer(('127.0.0.1',config['port']),Handler)
    print(f'Regime Lab: http://127.0.0.1:{config["port"]} (Ctrl+C to stop)',flush=True)
    try:
        server.serve_forever()
    finally:
        engine.stopping.set()
        server.server_close()
