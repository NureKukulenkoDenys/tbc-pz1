from core import *
from copy import deepcopy


def reject(title, action, expected):
    print(title)
    try:
        action()
    except ValueError as e:
        assert expected in str(e), str(e)
        print('ВІДХИЛЕНО |', e)
    else:
        raise AssertionError('Перевірка не спрацювала')


if __name__ == '__main__':
    k,a = wallet()
    _,b = wallet()
    chain, pool = [GENESIS], []
    mine(chain,pool,a)
    tx = payment(k,b,12,1,0)
    admit(chain,pool,tx)
    mine(chain,pool,b)
    mine(chain,pool,b)
    copy = deepcopy(chain)
    copy[2]['transactions'][1]['amount'] = 90
    reject('01  Блок 2 | суму змінено з 12 на 90',lambda:validate(copy),'Меркла')
    copy = deepcopy(chain)
    h = copy[2]['header']
    h['timestamp'] = copy[3]['header']['timestamp']
    copy[2] = solve(h,copy[2]['transactions'])
    reject('02  Блок 2 | час змінено, PoW та хеш обчислено заново',lambda:validate(copy),'розрив')
    fake = dict(payment(k,b,1,0,1), signature='00'*64)
    reject('03  Новий платіж | підпис замінено нулями',lambda:admit(chain,pool,fake),'підпис')
    amount = validate(chain).balance[a]
    admit(chain,pool,payment(k,b,amount,0,1))
    reject(f'04  Зарезервовано {amount} із {amount} | спроба витратити ще {amount}',
           lambda:admit(chain,pool,payment(k,b,amount,0,2)),'коштів')
    reject('05  Повтор підтвердженого платежу | nonce = 0',
           lambda:admit(chain,[],tx),'nonce')
