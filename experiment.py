from core import *
import statistics as st
import csv
from pathlib import Path
import matplotlib.pyplot as plt

out = Path('results')
out.mkdir(exist_ok=True)
means, low, high = [], [], []
with open(out/'times.csv','w',newline='') as f:
    w = csv.writer(f)
    w.writerow(['difficulty','trial','attempts','ms'])
    for d in range(1,5):
        times = []
        for i in range(30):
            h = dict(index=1, previous=GENESIS['hash'], timestamp=time.time_ns()//1000000+i,
                     root=merkle([dict(amount=BASE,recipient=digest([d,i]))]),difficulty=d)
            start = time.perf_counter_ns()
            b = solve(h,[dict(amount=BASE,recipient=digest([d,i]))])
            ms = (time.perf_counter_ns()-start)/1e6
            times.append(ms)
            w.writerow([d,i+1,b['header']['nonce']+1,ms])
        m = st.mean(times)
        means.append(m)
        low.append(m-min(times))
        high.append(max(times)-m)
        print(d, min(times),m,max(times))
fig, ax = plt.subplots(figsize=(8,4.1),layout='constrained')
ax.errorbar(range(1,5),means,yerr=[low,high],fmt='o-',capsize=7,color='#164a84',
            ecolor='#278b89',lw=2,label='Середнє та діапазон від мінімуму до максимуму')
ax.set(yscale='log',xticks=range(1,5),xlabel='Кількість початкових нулів',ylabel='Час майнінгу, мс')
ax.grid(axis='y',alpha=.3)
ax.legend(loc='upper left',frameon=False)
fig.savefig(out/'plot.png',dpi=190)
