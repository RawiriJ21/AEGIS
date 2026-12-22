"""Plant one slow-moving edge in generated markets and compare which test design finds it.

Research script, not part of AEGIS. Needs numpy. The edge is slow by assumption (half-life of 126
sessions), so this cannot show that breakouts fail on a fast edge. Run: python scripts/design_power.py
"""
from multiprocessing import Pool

import numpy as np

D=2520; W=252; B=20
def blockt(vals,days):   # mean and t, 20-session clusters, as in regimes.estimate
    vals=np.asarray(vals); days=np.asarray(days)//B; m=vals.mean(); u,ix=np.unique(days,return_inverse=True); G=len(u)
    s=np.bincount(ix,vals-m); se=np.sqrt(G/(G-1)*(s**2).sum())/len(vals); return m,m/se,G
def sim(a):
    seed,sd=a; g=np.random.default_rng(seed); N=500
    f=.011*g.standard_normal(D); st=.005*g.standard_normal((2,D)); se=.006*g.standard_normal((10,D))
    k=np.arange(N); phi=.5**(1/126); mu=np.empty((N,D)); x=g.standard_normal(N)
    for t in range(D): x=phi*x+np.sqrt(1-phi*phi)*g.standard_normal(N); mu[:,t]=x
    r=f+st[k%2]+se[k%10]+.013*g.standard_normal((N,D))+mu*sd/252
    p=np.cumsum(r,1); out={}
    # breakout: close above prior 20 closes, enter next session, hold 5, against same-date universe, 20bp extra cost
    from numpy.lib.stride_tricks import sliding_window_view as sw
    hi=sw(p,20,1).max(2)     # hi[:,j] covers j..j+19
    sig=np.zeros((N,D),bool); sig[:,20:]=p[:,20:]>hi[:,:-1][:,:D-20]
    fwd=np.full((N,D),np.nan); fwd[:,:D-6]=p[:,6:]-p[:,1:D-5]
    for n in(12,500):
        v=[];d=[]; free=np.zeros(n,int)
        for t in range(W,D-6):
            s=np.where(sig[:n,t]&(free<=t))[0]
            if len(s): free[s]=t+6; v.append(1e4*(fwd[s,t].mean()-fwd[:n,t].mean())-20); d.append(t)
        out[f'breakout {n}']=(*blockt(v,d),v,5)
    # monthly ranking: 12-1 month return, top fifth against universe, cost on turnover 10bp round trip per name replaced
    v=[];d=[];old=set()
    for t in range(W,D-22,21):
        top=np.argsort(p[:,t-21]-p[:,t-W])[-100:]; new=set(top.tolist()); turn=1-len(new&old)/100 if old else 1
        v.append(1e4*((p[top,t+22]-p[top,t+1]).mean()-(p[:,t+22]-p[:,t+1]).mean())-10*turn); d.append(t); old=new
    m,tt,G=blockt(v,np.arange(len(v))*B); out['monthly rank 500']=(m,tt,G,v,21)
    return {k:(x[0],x[1],x[2],x[0]*252/x[4]/100) for k,x in out.items()}
if __name__=='__main__':
    for sd in (0, .07, .10, .20):
        with Pool(2) as p: R=p.map(sim,[(1000+i,sd) for i in range(100)])
        print(f'planted cross-section sd {sd:.0%} a year')
        for k in R[0]:
            a=np.array([x[k] for x in R]); print(f'  {k:18} mean net {a[:,0].mean():+6.1f} bp/holding  annualised {a[:,3].mean():+5.1f}%  median t {np.median(a[:,1]):+5.2f}  found (t>2) {np.mean(a[:,1]>2):.0%}  blocks {a[:,2].mean():.0f}')
