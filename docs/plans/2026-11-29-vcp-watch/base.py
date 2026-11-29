import sys, numpy as np, pandas as pd
S=sys.argv[1]; SLIP=0.001
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
s50,s200=C.rolling(50).mean(),C.rolling(200).mean()
tmpl=(C>s200)&(s200>s200.shift(21))&(s50>s200)&(C>=H.rolling(252).max()*0.75)&(C>=L.rolling(252).min()*1.3)
lo20=L.rolling(20).min().shift(1); rng=np.random.default_rng(5)
def rand(filt,stoppct,p):
    out=[]
    for t in C.columns:
        o,l,ok,l20=O[t].values,L[t].values,filt[t].values,lo20[t].values; n=len(o); i=260
        while i<n-1:
            if not(ok[i] and rng.random()<p): i+=1; continue
            e=i+1; px=o[e]*(1+SLIP); stop=px*(1-stoppct)
            if l[e]<=stop: out.append((C.index[e],-1,-stoppct)); i=e+1; continue
            for kk in range(e+1,n):
                if l[kk]<=stop: ex=min(o[kk],stop); break
                if l[kk]<l20[kk]: ex=min(o[kk],l20[kk]); break
            else: break
            ex*=1-SLIP; out.append((C.index[e],(ex-px)/(px-stop),ex/px-1)); i=kk+1
    T=pd.DataFrame(out,columns=["d","R","ret"]); return T[T.d>="2016-01-01"]
def rep(n,T):
    x=T[T.d.dt.year!=2025]
    return f"{n:34s} {len(T):5d}건 평균 {T.R.mean():+.2f}R (2025제외 {x.R.mean():+.2f}R) 승률 {(T.R>0).mean():.0%} 한 번 수익 {T.ret.mean()*100:+.2f}% (2025제외 {x.ret.mean()*100:+.2f}%)"
print(rep("아무 날(추세 종목, 손절 4.6%)",rand(tmpl,0.046,0.01)))
print(rep("아무 날(추세 종목, 손절 5.3%)",rand(tmpl,0.053,0.01)))
print(rep("아무 날(전 종목, 손절 4.6%)",rand(C.notna(),0.046,0.004)))
for m in ("pivot","nextopen"):
    T=pd.read_pickle(S+f"/vcp_{m}.pkl"); print(rep("VCP "+m,T))
