from core import *
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen
import threading
import sys


def api(port, path, data=None):
    with urlopen(f'http://127.0.0.1:{int(port)}/'+path,
                 None if data is None else encode(data), timeout=15) as r:
        return json.load(r)


def run(port, folder):
    path = Path(folder)/f'{port}.json'
    path.parent.mkdir(exist_ok=True, parents=True)
    chain = json.loads(path.read_bytes()) if path.exists() else [GENESIS]
    validate(chain)
    pool, keys, peers = [], {}, set()
    lock = threading.Lock()

    def save():
        temp = path.with_suffix('.tmp')
        temp.write_bytes(encode(chain))
        temp.replace(path)

    def relay(targets, route, data):
        for p in targets:
            try:
                api(p, route, data)
            except OSError:
                pass

    def action(route, x):
        event = None
        if route == 'state':
            s = validate(chain)
            return dict(port=port, height=len(chain)-1, tip=chain[-1]['hash'],
                        work=work(chain), peers=sorted(peers), pool=pool,
                        balances=dict(s.balance), wallets=list(keys)), None
        if route == 'chain':
            return chain, None
        if route == 'validate':
            validate(chain)
            return True, None
        if route == 'balance':
            return validate(chain).balance[x['address']], None
        if route == 'wallet':
            k, a = wallet()
            keys[a] = k
            return a, None
        if route in ('peer','drop'):
            p = int(x['port'])
            check(1024 <= p <= 65535 and p != port, 'Порт')
            (peers.add if route == 'peer' else peers.discard)(p)
            return sorted(peers), None
        if route in ('send','tx'):
            if route == 'send':
                a = x['sender']
                x = payment(keys[a], x['recipient'], x['amount'], x['fee'], reserve(chain,pool).next[a])
            admit(chain, pool, x)
            return digest(x), ('tx', x)
        if route == 'mine':
            b = mine(chain, pool, x['address'])
            save()
            return b, ('blocks', chain.copy())
        if route == 'blocks':
            changed = adopt(chain, pool, x)
            if changed:
                save()
                event = ('blocks', chain.copy())
            return changed, event
        raise ValueError('Маршрут')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self, data, status=200, mime='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', mime+'; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == '/':
                return self.answer(Path(__file__).with_name('index.html').read_bytes(),200,'text/html')
            if self.path not in ('/chain','/state','/validate'):
                return self.send_error(404)
            self.handle_api()

        def do_POST(self):
            if self.headers.get('Origin') not in (None, f'http://127.0.0.1:{port}'):
                return self.send_error(403)
            self.handle_api()

        def handle_api(self):
            try:
                n = int(self.headers.get('Content-Length',0))
                check(0 <= n <= 8000000, 'Розмір')
                x = json.loads(self.rfile.read(n)) if n else {}
                route = self.path[1:]
                if route == 'sync':
                    with lock:
                        targets = list(peers)
                    for p in targets:
                        try:
                            other = api(p,'chain')
                            with lock:
                                action('blocks',other)
                            for tx in api(p,'state')['pool']:
                                try:
                                    with lock:
                                        action('tx',tx)
                                except ValueError:
                                    pass
                        except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError):
                            continue
                    with lock:
                        snapshot, pending = chain.copy(), pool.copy()
                    relay(targets,'blocks',snapshot)
                    for tx in pending:
                        relay(targets,'tx',tx)
                    route = 'state'
                with lock:
                    result, event = action(route,x)
                    body = encode(result)
                    targets = list(peers)
                if event:
                    relay(targets,*event)
                self.answer(body)
            except Exception as e:
                self.answer(encode(dict(error=str(e))),400)

    ThreadingHTTPServer(('127.0.0.1',port), Handler).serve_forever()


if __name__ == '__main__':
    run(int(sys.argv[1]),sys.argv[2])
