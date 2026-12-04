# 같은 시장 국면 거르기를 아무 날 기준선에도 걸어, VCP의 개선이 '종목 고르기' 덕인지 '시장 고르기' 덕인지 가른다
import sys, numpy as np, pandas as pd, warnings, yfinance as yf; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
idx=C.index; lo20=L.rolling(20).min().shift(1); trend,_,_,_=vw.frames(H,L,C,V)
spy=yf.download("SPY",start="2015-01-01",end="2026-11-29",auto_adjust=True,progress=False)["Close"].squeeze().reindex(idx).ffill()
spy_up=((spy>spy.rolling(200).mean())&(spy.rolling(50).mean()>spy.rolling(200).mean())).shift(1).fillna(False)
breadth=(((C>C.rolling(200).mean())&M).sum(1)/M.sum(1)).shift(1)
def go(mask,name):
    filt=(trend&M).mul(mask,axis=0).astype(bool); res=[]
    for seed in range(5):
        rng=np.random.default_rng(seed); out=[]
        for t in C.columns:
            o,l,ok,l20=O[t].values,L[t].values,filt[t].values,lo20[t].values; n=len(o); i=260
            while i<n-1:
                if not(ok[i] and rng.random()<0.01): i+=1; continue
                e=i+1; px=o[e]*(1+SLIP); stop=px*(1-0.046)
                if l[e]<=stop: out.append((idx[e],-1)); i=e+1; continue
                for k in range(e+1,n):
                    if l[k]<=stop: ex=min(o[k],stop); break
                    if l[k]<l20[k]: ex=min(o[k],l20[k]); break
                else: break
                ex*=1-SLIP; out.append((idx[e],(ex-px)/(px-stop))); i=k+1
        T=pd.DataFrame(out,columns=["d","R"]); T=T[T.d>="2016-01-01"]
        a=T[T.d<"2021-01-01"]; b=T[T.d>="2021-01-01"]; x=T[T.d.dt.year!=2025]
        res.append((x.R.mean(),a.R.mean(),b.R.mean(),(T.R>0).mean()))
    m=np.array(res).mean(0); print(f"{name:28s} 25제외 {m[0]:+.2f}R | 16~20 {m[1]:+.2f}R 21~ {m[2]:+.2f}R 승률 {m[3]:.0%}",flush=True)
go(pd.Series(True,index=idx),"아무 날 — 거르기 없음")
go(spy_up,"아무 날 — SPY 상승 국면")
go(breadth>=0.6,"아무 날 — 200일선 위 60%↑")
