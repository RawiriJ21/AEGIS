"""Practice after the registered run, own seed, 400 tests a case. Not a result. See PEER_EVIDENCE.md. Two things the registered study left out: shares that react more strongly to the market, and trades of unequal length."""
from math import sqrt
from multiprocessing import Pool
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence, peer_evidence as peer
from scripts.persistence_assessment import conditions
H=5
def world(rng,n,length,market,beta,uneven,count,shares=200,sectors=11,like="lasting",hedge=False):
    g=rng.gauss; L=lambda:conditions(rng,n+H,length,"random")[0]
    m=[market*x+55*g(0,1) for x in L()]
    b=[1+beta*g(0,1) for _ in range(shares)]
    taste=L() if like=="lasting" else [1]*(n+H)
    own=[L() for _ in range(shares)]
    rows=[]
    for t in range(n):
        for j in rng.sample(range(shares),count):
            z=(b[j]-1)/beta if beta else 0
            s=0.7*taste[t]*z+0.7*own[j][t]+g(0,1)
            h=H if not uneven else (H if s>0 else rng.choice((1,2,3)))
            r=b[j]*sum(m[t:t+h])+sqrt(h*7000)*g(0,1)
            rows.append(dict(day=t,side="long",sector=j%sectors,share=j,score=s,taken=s>0,result=r))
    return rows
def one(a):
    seed,c=a; rng=random.Random(seed); rows=world(rng,**c); size=max(confidence.BLOCK,confidence.PER_HOLD*H)
    out=[]
    for f,t in ((peer.estimate(peer.rate(rows),size),.5),(peer.estimate(peer.gain(rows),size),0)): out.append(None if f["low"] is None else (f["low"]>t,f["high"]<t))
    return out
if __name__=="__main__":
    base=dict(n=800,length=252,market=10,beta=0,uneven=False,count=20)
    cases=[("plain",{}),("beta .3 drift 10",dict(beta=.3)),("beta .3 drift 20",dict(beta=.3,market=20)),("beta .3 drift 55",dict(beta=.3,market=55)),("beta .3 always liked, drift 10",dict(beta=.3,like="always")),("beta .3 always liked, drift 20",dict(beta=.3,market=20,like="always")),
      ("unequal length drift 10",dict(uneven=True)),("unequal length drift 20",dict(uneven=True,market=20)),("unequal length drift 5",dict(uneven=True,market=5))]
    R=400
    with Pool(9) as p:
        for i,(name,c) in enumerate(cases):
            got=p.map(one,[(910_000_000+i*10**5+k,{**base,**c}) for k in range(R)],8)
            print(f"{name:34}"," · ".join(f"{m} false good {sum(g[j][0] for g in got if g[j])/max(1,sum(1 for g in got if g[j])):.1%} false bad {sum(g[j][1] for g in got if g[j])/max(1,sum(1 for g in got if g[j])):.1%}" for j,m in enumerate(("rate","gain"))),flush=True)
