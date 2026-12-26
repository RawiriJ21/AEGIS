"""Practice after the registered run, own seed, 400 tests a case. Not a result. See PEER_EVIDENCE.md. Correction: every trade over the same number of sessions, minus its own market reaction (known before, with an error) times the market."""
from math import sqrt
from multiprocessing import Pool
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import confidence, peer_evidence as peer
from scripts.persistence_assessment import conditions
H=5
def world(rng,n,length,market,err,count,like,sbeta=0,sdrift=0,skill=0,shares=200,sectors=11):
    g=rng.gauss; L=lambda:conditions(rng,n+H,length,"random")[0]
    m=[market*x+55*g(0,1) for x in L()]
    sec=[[sdrift*x+32*g(0,1) for x in L()] for _ in range(sectors)]
    b=[1+.3*g(0,1) for _ in range(shares)]; e=[err*g(0,1) for _ in range(shares)]; sb=[1+sbeta*g(0,1) for _ in range(shares)]
    taste=L() if like=="lasting" else [1]*(n+H); own=[L() for _ in range(shares)]; rows=[]
    for t in range(n):
        M=sum(m[t:t+H]); Q=[sum(s[t:t+H]) for s in sec]
        for j in rng.sample(range(shares),count):
            seen=b[j]+e[j]; s=0.7*taste[t]*(seen-1)/sqrt(.09+err*err)+0.7*own[j][t]+g(0,1)
            r=(b[j]-seen)*M+sb[j]*Q[j%sectors]+sqrt(H*6000)*g(0,1)+(skill if s>0 else 0)
            rows.append(dict(day=t,side="long",sector=j%sectors,share=j,score=s,taken=s>0,result=r))
    return rows
def one(a):
    seed,c=a; rows=world(random.Random(seed),**c); size=max(confidence.BLOCK,confidence.PER_HOLD*H)
    return [None if f["low"] is None else (f["low"]>t,f["high"]<t) for f,t in ((peer.estimate(peer.rate(rows),size),.5),(peer.estimate(peer.gain(rows),size),0))]
if __name__=="__main__":
    base=dict(n=800,length=252,market=20,err=0,count=20,like="always")
    cases=[(f"error {e} drift {d} {l}",dict(err=e,market=d,like=l)) for e in (0,.1,.2) for d in (10,20,55) for l in ("always","lasting") if not(e==0 and d!=20)]
    cases+=[("sector reactions .3 drift 10",dict(err=.1,sbeta=.3,sdrift=10)),("sector reactions .3 drift 30",dict(err=.1,sbeta=.3,sdrift=30))]
    R=400
    with Pool(9) as p:
        for i,(name,c) in enumerate(cases):
            got=[g for g in p.map(one,[(920_000_000+i*10**5+k,{**base,**c}) for k in range(R)],8)]
            f=lambda j,x:sum(g[j][x] for g in got if g[j])/max(1,sum(1 for g in got if g[j]))
            print(f"{name:32} rate good {f(0,0):.1%} bad {f(0,1):.1%} · gain good {f(1,0):.1%} bad {f(1,1):.1%}",flush=True)
