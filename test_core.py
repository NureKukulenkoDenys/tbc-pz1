from core import *
import unittest
from copy import deepcopy


class Tests(unittest.TestCase):
    def setUp(self):
        self.key,self.a = wallet()
        self.other,self.b = wallet()
        self.c,self.p = [GENESIS],[]
        mine(self.c,self.p,self.a)
        self.tx = payment(self.key,self.b,12,1,0)

    def add(self):
        admit(self.c,self.p,self.tx)

    def test_encoding(self):
        self.assertEqual(encode(dict(b=2,a=1)),b'{"a":1,"b":2}')

    def test_even(self):
        self.assertEqual(merkle([1,2]),sha(bytes.fromhex(digest(1)+digest(2))))

    def test_odd(self):
        a,b,c = [bytes.fromhex(digest(i)) for i in (1,2,3)]
        self.assertEqual(merkle([1,2,3]),sha(bytes.fromhex(sha(a+b)+sha(c+c))))

    def test_signature(self):
        with self.assertRaisesRegex(ValueError,'підпис'):
            verify(dict(self.tx,amount=10))

    def test_sender(self):
        with self.assertRaisesRegex(ValueError,'адреси'):
            verify(dict(self.tx,sender=self.b))

    def test_duplicate(self):
        self.add()
        with self.assertRaisesRegex(ValueError,'Дублікат'):
            self.add()

    def test_nonce_gap(self):
        with self.assertRaisesRegex(ValueError,'nonce'):
            admit(self.c,[],payment(self.key,self.b,1,0,2))

    def test_double_spend(self):
        self.add()
        with self.assertRaisesRegex(ValueError,'коштів'):
            admit(self.c,self.p,payment(self.key,self.b,37,1,1))

    def test_replay(self):
        self.add()
        mine(self.c,self.p,self.b)
        with self.assertRaisesRegex(ValueError,'nonce'):
            self.add()

    def test_reward(self):
        self.add()
        mine(self.c,self.p,self.b)
        self.assertEqual(validate(self.c).balance[self.b],63)

    def test_excess_reward(self):
        t = [dict(amount=51,recipient=self.a)]
        self.c[1] = solve(dict(self.c[1]['header'],root=merkle(t)),t)
        with self.assertRaisesRegex(ValueError,'Винагорода'):
            validate(self.c)

    def test_tamper(self):
        self.add()
        mine(self.c,self.p,self.a)
        self.tx['amount'] = 22
        with self.assertRaisesRegex(ValueError,'Меркла'):
            validate(self.c)

    def test_link(self):
        mine(self.c,self.p,self.b)
        self.c[2]['header']['previous'] = ZERO
        with self.assertRaisesRegex(ValueError,'розрив'):
            validate(self.c)

    def test_genesis(self):
        with self.assertRaises(ValueError):
            validate([dict(GENESIS, hash=ZERO)])

    def test_pow(self):
        block = self.c[1]
        while block['hash'].startswith('00'):
            block['header']['nonce'] += 1
            block['hash'] = digest(block['header'])
        with self.assertRaisesRegex(ValueError,'PoW'):
            validate(self.c)

    def test_adjustment_and_work(self):
        fast,slow = [GENESIS],[GENESIS]
        for i in range(1,7):
            mine(fast,[],self.a,i*20)
            mine(slow,[],self.a,i*5000)
        mine(slow,[],self.a,35000)
        self.assertEqual([fast[-1]['header']['difficulty'], slow[-1]['header']['difficulty']],[3,1])
        self.assertTrue(adopt(slow,[],fast))
        self.assertEqual(slow,fast)

    def test_fee_limit(self):
        pool = [payment(self.key,self.b,1,f,i) for i,f in enumerate([1,9,3])]
        pool.append(payment(self.other,self.a,1,5,0))
        self.assertEqual([t['fee'] for t in select(pool)],[5,1,9])

    def test_reorg(self):
        fork = self.c.copy()
        self.add()
        mine(self.c,self.p,self.a)
        for _ in range(2):
            mine(fork,[],self.b)
        self.assertTrue(adopt(self.c,self.p,fork))
        self.assertEqual(self.p,[self.tx])

    def test_roundtrip(self):
        self.assertEqual(validate(json.loads(encode(self.c))).balance[self.a],50)

    def test_zero(self):
        with self.assertRaises(ValueError):
            verify(payment(self.key,self.b,0,0,0))


if __name__ == '__main__':
    unittest.main()
