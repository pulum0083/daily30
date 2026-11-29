# 실전 기록판 시안 데이터 — 9/1부터 기록했다면(산 날 S&P 500 구성 종목만), 매매마다 같은 날짜 SPY와 비교
import sys, json, numpy as np, pandas as pd, yfinance as yf, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; START=pd.Timestamp("2026-09-01"); END=pd.Timestamp("2026-11-25")
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
spy=yf.download("SPY",start="2026-08-01",end="2026-11-26",auto_adjust=True,progress=False)["Close"].squeeze()
def spy_ret(b,s):
    p0=spy[spy.index<b].iloc[-1]; p1=spy[spy.index<=s].iloc[-1]; return p1/p0-1
out={"start":"2026-09-01","asof":"2026-11-25"}
for k,f in (("q","res_q.pkl"),("v","res_v.pkl")):
    T=pd.read_pickle(S+"/"+f); T=T[(T.buy>=START)&[b>=add.get(t,pd.Timestamp("1900")) for t,b in zip(T.t,T.buy)]]
    done=T[~T.open].copy(); live=T[T.open].copy()
    done["spy"]=[spy_ret(b,s) for b,s in zip(done.buy,done.sell)]
    done=done.sort_values("sell")
    cum=[]; a=b2=0
    for r in done.itertuples(): a+=r.ret*100; b2+=r.spy*100; cum.append((str(r.sell.date()),round(a,2),round(b2,2)))
    out[k]=dict(n=len(done),win=round(float((done.ret>0).mean()*100)) if len(done) else None,
        avg=round(float(done.ret.mean()*100),1) if len(done) else None, spy=round(float(done.spy.mean()*100),1) if len(done) else None,
        best=(done.loc[done.ret.idxmax()].t, round(float(done.ret.max()*100),1)) if len(done) else None,
        worst=(done.loc[done.ret.idxmin()].t, round(float(done.ret.min()*100),1)) if len(done) else None,
        live=len(live), live_avg=round(float(live.ret.mean()*100),1) if len(live) else None, cum=cum)
    print(k, {x:out[k][x] for x in ("n","win","avg","spy","best","worst","live","live_avg")}, "누적끝", cum[-1] if cum else None)
json.dump(out,open(S+"/sb_data.json","w"),ensure_ascii=False,default=str)
