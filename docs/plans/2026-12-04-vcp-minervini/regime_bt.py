# VCP 돌파 성적을 시장 국면(SPY 200일선 위·50일선 > 200일선, 산 날 전날 기준)으로 나누고, 아무 날 기준선을 시드 30개로 다시 잰다
# 실행: 저장소 루트에서 python3 docs/plans/2026-12-04-vcp-minervini/regime_bt.py <데이터 폴더>  (데이터는 dl.py)
import sys, json, numpy as np, pandas as pd, warnings, yfinance as yf; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
idx=C.index; I=len(C)-1; lo20=L.rolling(20).min().shift(1)
trend,dry,_,v50=vw.frames(H,L,C,V); tr=trend&M
spy=yf.download("SPY",start="2015-01-01",end="2026-11-29",auto_adjust=True,progress=False)["Close"].squeeze().reindex(idx).ffill()
up=vw.market_up_series(spy)                       # 그날 종가 기준 — 돌파한 날은 전날 값을 본다
out=[]
for t in C.columns:
    o,h,l,c,v=(x[t].to_numpy(dtype=float) for x in (O,H,L,C,V))
    for r in vw.scan(o,h,l,c,v,tr[t].to_numpy(),dry[t].to_numpy(),lo20[t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I)[0]:
        if r["ex_i"] is None: continue
        px=r["entry"]*(1+SLIP); ex=r["ex"]*(1-SLIP)
        out.append((idx[r["j"]],(ex-px)/(px-r["stop"]),bool(up.iloc[r["j"]-1])))
T=pd.DataFrame(out,columns=["d","R","up"]); T=T[T.d>="2016-01-01"]
def s(T):
    x=T[T.d.dt.year!=2025]; r=T[T.d.dt.year>=2021]
    return dict(n=len(T),avg=round(T.R.mean(),3),ex25=round(x.R.mean(),3),recent=round(r.R.mean(),3),n_recent=len(r),win=round((T.R>0).mean(),3))
res={"vcp":s(T),"vcp_up":s(T[T.up]),"vcp_down":s(T[~T.up])}
filt=tr
upd=up.shift(1).fillna(False).to_numpy()
rr=[]
for seed in range(30):
    rng=np.random.default_rng(seed); o_=[]
    for t in C.columns:
        o,l,ok,l20=O[t].values,L[t].values,filt[t].values,lo20[t].values; n=len(o); i=260
        while i<n-1:
            if not(ok[i] and rng.random()<0.01): i+=1; continue
            e=i+1; px=o[e]*(1+SLIP); stop=px*(1-0.046)
            if l[e]<=stop: o_.append((idx[e],-1.0,upd[e])); i=e+1; continue
            for k in range(e+1,n):
                if l[k]<=stop: ex=min(o[k],stop); break
                if l[k]<l20[k]: ex=min(o[k],l20[k]); break
            else: break
            ex*=1-SLIP; o_.append((idx[e],(ex-px)/(px-stop),upd[e])); i=k+1
    R=pd.DataFrame(o_,columns=["d","R","up"]); R=R[R.d>="2016-01-01"]; rr.append((s(R),s(R[R.up]),s(R[~R.up])))
avg=lambda k,f:round(float(np.mean([x[k][f] for x in rr])),3)
for i,name in enumerate(("rand","rand_up","rand_down")):
    res[name]={f:avg(i,f) for f in ("ex25","recent","win","avg")}
res["rand_recent_range"]=[round(min(x[0]["recent"] for x in rr),3),round(max(x[0]["recent"] for x in rr),3)]
res["down_share"]=round(float((~T.up).mean()),3)
print(json.dumps(res,ensure_ascii=False,indent=1))
