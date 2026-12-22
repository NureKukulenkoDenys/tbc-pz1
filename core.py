import hashlib
import json
import time
import re
from collections import Counter
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

K, TARGET, LIMIT, BASE = 5, 2000, 3, 50
ZERO = "0"*64


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(encode(obj))


def wallet():
    key = Ed25519PrivateKey.generate()
    return key, sha(key.public_key().public_bytes_raw())


def payment(key, recipient, amount, fee, nonce):
    pub = key.public_key().public_bytes_raw()
    data = dict(sender=sha(pub), recipient=recipient, amount=amount,
                fee=fee, nonce=nonce, public=pub.hex())
    return dict(data, signature=key.sign(encode(data)).hex())


def address(s):
    return isinstance(s, str) and re.fullmatch('[0-9a-f]{64}', s)


def verify(tx):
    check(set(tx) == set('sender recipient amount fee nonce public signature'.split()), 'Поля')
    data = tx.copy()
    signature = data.pop('signature')
    check(address(data['recipient']) and address(data['public']), 'Адреса або ключ')
    pub = bytes.fromhex(data['public'])
    check(sha(pub) == data['sender'], 'Невідповідність адреси')
    for k in ('amount', 'fee', 'nonce'):
        check(type(data[k]) is int and data[k] >= 0, 'Числове поле')
    check(data['amount'] > 0, 'Нульова сума')
    check(re.fullmatch('[0-9a-f]{128}', signature), 'Формат підпису')
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(bytes.fromhex(signature), encode(data))
    except InvalidSignature:
        raise ValueError('Недійсний підпис Ed25519') from None


def merkle(txs):
    level = [bytes.fromhex(digest(t)) for t in txs]
    if not level:
        return ZERO
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(a+b).digest()
                 for a, b in zip(level[::2], level[1::2])]
    return level[0].hex()


def solve(header, txs):
    h = header.copy()
    h['nonce'] = 0
    prefix = '0'*h['difficulty']
    while True:
        value = digest(h)
        if value.startswith(prefix):
            return dict(header=h, transactions=txs, hash=value)
        h['nonce'] += 1


GENESIS = solve(dict(index=0, timestamp=0, previous=ZERO, root=ZERO, difficulty=1), [])


def difficulty(chain):
    n = len(chain)-1
    if not n:
        return 2
    d = chain[-1]['header']['difficulty']
    if n % K == 0:
        elapsed = chain[-1]['header']['timestamp'] - chain[-K]['header']['timestamp']
        expected = (K-1)*TARGET
        d += int(elapsed < expected/2) - int(elapsed > expected*2)
    return max(1, min(4, d))


def work(chain):
    return sum(16**b['header']['difficulty'] for b in chain[1:])


class State:
    def __init__(self):
        self.balance = Counter()
        self.next = Counter()
        self.seen = set()

    def spend(self, tx, pending=False):
        verify(tx)
        a = tx['sender']
        uid = digest(tx)
        check(uid not in self.seen, 'Дублікат транзакції')
        check(tx['nonce'] == self.next[a], f"Некоректний nonce: очікується {self.next[a]}")
        cost = tx['amount'] + tx['fee']
        check(self.balance[a] >= cost, 'Недостатньо вільних коштів')
        self.balance[a] -= cost
        self.next[a] += 1
        self.seen.add(uid)
        if not pending:
            self.balance[tx['recipient']] += tx['amount']


def validate(chain):
    check(chain and encode(chain[0]) == encode(GENESIS), 'Генезис')
    state = State()
    history = [GENESIS]
    for i, b in enumerate(chain[1:], 1):
        check(set(b) == {'header', 'transactions', 'hash'}, 'Поля блоку')
        h, txs = b['header'], b['transactions']
        check(set(h) == set(GENESIS['header']), 'Заголовок')
        check(h['previous'] == history[-1]['hash'], f'Блок {i}: розрив зв’язку з попереднім блоком')
        for k in ('index','timestamp','nonce','difficulty'):
            check(type(h[k]) is int and h[k] >= 0, 'Тип заголовка')
        check(h['index'] == i and h['timestamp'] > history[-1]['header']['timestamp'], 'Номер або час')
        check(h['difficulty'] == difficulty(history), 'Складність')
        check(digest(h) == b['hash'] and b['hash'].startswith('0'*h['difficulty']), 'Хеш або PoW')
        check(isinstance(txs, list) and 1 <= len(txs) <= LIMIT+1, 'Розмір блоку')
        check(merkle(txs) == h['root'], f'Блок {i}: корінь Меркла не збігається')
        for tx in txs[1:]:
            state.spend(tx)
        miner = txs[0]['recipient']
        total = BASE + sum(t['fee'] for t in txs[1:])
        check(address(miner) and encode(txs[0]) == encode(dict(recipient=miner, amount=total)), 'Винагорода')
        state.balance[miner] += total
        history.append(b)
    return state


def reserve(chain, pool):
    s = validate(chain)
    for t in pool:
        s.spend(t, True)
    return s


def admit(chain, pool, tx):
    s = reserve(chain, pool)
    verify(tx)
    check(tx not in pool, 'Дублікат у мемпулі')
    check(tx['nonce'] >= s.next[tx['sender']], f"Старий nonce: очікується {s.next[tx['sender']]}")
    s.spend(tx, True)
    pool.append(tx)


def select(pool):
    queue, chosen = pool.copy(), []
    while queue and len(chosen) < LIMIT:
        first = {}
        for tx in queue:
            first.setdefault(tx['sender'], tx)
        best = max(first.values(), key=lambda t: t['fee'])
        chosen.append(best)
        queue.remove(best)
    return chosen


def mine(chain, pool, miner, stamp=None):
    chosen = select(pool)
    reward = dict(recipient=miner, amount=BASE+sum(t['fee'] for t in chosen))
    txs = [reward]+chosen
    prev = chain[-1]
    now = stamp or max(time.time_ns()//1000000, prev['header']['timestamp']+1)
    h = dict(index=len(chain), timestamp=now, previous=prev['hash'],
             root=merkle(txs), difficulty=difficulty(chain))
    b = solve(h, txs)
    validate(chain+[b])
    chain.append(b)
    for t in chosen:
        pool.remove(t)
    return b


def adopt(chain, pool, candidate):
    validate(candidate)
    if work(candidate) <= work(chain):
        return False
    pending = [t for b in chain[1:] for t in b['transactions'][1:]] + pool
    chain[:] = candidate
    pool.clear()
    for tx in sorted(pending, key=lambda t: t['nonce']):
        try:
            admit(chain, pool, tx)
        except ValueError:
            continue
    return True
