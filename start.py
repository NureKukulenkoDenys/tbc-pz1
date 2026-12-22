import subprocess
import sys
import time
import tempfile
from pathlib import Path
from node import api

PORTS = [8101,8102,8103]
A,B,C = PORTS


def connect(route):
    for p in (A,B):
        api(p,route,dict(port=C))
        api(C,route,dict(port=p))


def show(title):
    print(title)
    states = [api(p,'state') for p in PORTS]
    for s in states:
        print(f"{s['port']}   height={s['height']}   work={s['work']}   pool={len(s['pool'])}   tip={s['tip'][:12]}")
    return states


def demo():
    from core import payment, wallet
    key, a = wallet()
    b = api(B,'wallet',{})
    api(A,'mine',dict(address=a))
    states = show('1. Спільний блок із винагородою 50')
    assert len({s['tip'] for s in states}) == 1
    connect('drop')
    api(C,'tx',payment(key,b,7,1,0))
    api(C,'mine',dict(address=b))
    for _ in range(2):
        api(A,'mine',dict(address=a))
    states = show('2. Вузол 8103 ізольовано. Платіж 7 є лише в його блоці №2')
    assert states[0]['tip'] != states[2]['tip']
    connect('peer')
    api(C,'sync',{})
    states = show('3. Після синхронізації платіж повернувся в мемпул')
    assert all(len(s['pool']) == 1 for s in states)
    api(B,'mine',dict(address=a))
    states = show('4. Платіж підтверджено в блоці №4')
    assert len({s['tip'] for s in states}) == 1
    assert all(api(p,'balance',dict(address=b)) == 7 and api(p,'validate') for p in PORTS)
    print('Баланс отримувача = 7 на трьох вузлах. Перевірки пройдено.')

def main(demo_mode):
    with tempfile.TemporaryDirectory() as tmp:
        folder = tmp if demo_mode else 'data'
        processes = []
        try:
            for port in PORTS:
                proc = subprocess.Popen([sys.executable,str(Path(__file__).with_name('node.py')),str(port),folder])
                processes.append(proc)
                for _ in range(100):
                    time.sleep(.05)
                    if proc.poll() is not None:
                        raise RuntimeError(f'Вузол {port} не запустився')
                    try:
                        api(port,'state')
                        break
                    except OSError:
                        pass
                else:
                    raise RuntimeError('Тайм-аут')
            for p,q in [(A,B),(B,A)]:
                api(p,'peer',dict(port=q))
            connect('peer')
            for p in PORTS:
                api(p,'sync',{})
            if demo_mode:
                demo()
            else:
                print('http://127.0.0.1:8101/   Ctrl+C для зупинки', flush=True)
                while all(p.poll() is None for p in processes):
                    time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            for proc in processes:
                proc.terminate()
                proc.wait()


if __name__ == '__main__':
    main('--demo' in sys.argv)
