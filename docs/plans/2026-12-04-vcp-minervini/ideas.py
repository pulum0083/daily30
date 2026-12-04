# VCP 개선 후보 시험 — 시장 국면 거르기·청산 규칙·종가 확인 돌파·마지막 흔들림 폭. 기간을 둘로 나눠 일관성도 본다
import sys, numpy as np, pandas as pd, warnings, yfinance as yf; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
idx=C.index; I=len(C)-1
trend,dry,_,v50=vw.frames(H,L,C,V); tr=trend&M
lo={n:L.rolling(n).min().shift(1) for n in (10,20)}
s50=C.rolling(50).mean(); s10=C.rolling(10).mean()
spy=yf.download("SPY",start="2015-01-01",end="2026-11-29",auto_adjust=True,progress=False)["Close"].squeeze().reindex(idx).ffill()
spy_up=(spy>spy.rolling(200).mean())&(spy.rolling(50).mean()>spy.rolling(200).mean())
spy50=spy>spy.rolling(50).mean()
breadth=((C>C.rolling(200).mean())&M).sum(1)/M.sum(1)
base=[]
for t in C.columns:
    o,h,l,c,v=(x[t].to_numpy(dtype=float) for x in (O,H,L,C,V))
    trades,_=vw.scan(o,h,l,c,v,tr[t].to_numpy(),dry[t].to_numpy(),lo[20][t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I)
    for r in trades: base.append(dict(r,t=t))
print("신호",len(base))
def exit_sim(t,j,ent,stop,rule):
    o,l,c=O[t].values,L[t].values,C[t].values
    if l[j]<=stop: return j,stop
    risk=ent-stop; tgt=None
    for k in range(j+1,I+1):
        if l[k]<=stop: return k,min(o[k],stop)
        if rule=="lo20" and l[k]<lo[20][t].values[k]: return k,min(o[k],lo[20][t].values[k])
        if rule=="lo10" and l[k]<lo[10][t].values[k]: return k,min(o[k],lo[10][t].values[k])
        if rule=="ma50" and c[k]<s50[t].values[k]: return k+1 if k<I else None, (o[k+1] if k<I else None)
        if rule=="ma10" and c[k]<s10[t].values[k]: return k+1 if k<I else None, (o[k+1] if k<I else None)
        if rule=="be2R":   # 2R 오르면 손절을 본전으로, 그 뒤 20일 최저가
            if tgt is None and c[k]>=ent+2*risk: stop=max(stop,ent); tgt=1
            if l[k]<lo[20][t].values[k]: return k,min(o[k],lo[20][t].values[k])
        if rule=="t3R" and o[k]>=ent+3*risk: return k,o[k]
        if rule=="t3R" and c[k]>=ent+3*risk: return k,ent+3*risk
        if rule=="t3R" and l[k]<lo[20][t].values[k]: return k,min(o[k],lo[20][t].values[k])
    return None,None
def run(filt=lambda r:True, rule="lo20", close_entry=False):
    out=[]; busy={}
    for r in sorted(base,key=lambda r:r["j"]):
        t,j=r["t"],r["j"]
        if not filt(r) or j<=busy.get(t,-1): continue
        ent=r["entry"]
        if close_entry:
            c=C[t].values[j]
            if c<=r["pivot"]: continue
            ent=c; 
            if (ent-r["stop"])/ent>vw.MAX_STOP: continue
        stop=r["stop"]
        k,ex=exit_sim(t,j+ (1 if close_entry else 0) -(1 if close_entry else 0),ent,stop,rule) if not close_entry else exit_sim2(t,j,ent,stop,rule)
        if k is None: busy[t]=I+1; continue
        busy[t]=k; px=ent*(1+SLIP); ex*=(1-SLIP); out.append((idx[j],(ex-px)/(px-stop),ex/px-1))
    T=pd.DataFrame(out,columns=["d","R","ret"]); return T[T.d>="2016-01-01"]
def exit_sim2(t,j,ent,stop,rule):
    # 종가에 샀으면 그날은 청산 없음 — 다음 날부터
    o,l=O[t].values,L[t].values
    for k in range(j+1,I+1):
        if l[k]<=stop: return k,min(o[k],stop)
        if l[k]<lo[20][t].values[k]: return k,min(o[k],lo[20][t].values[k])
    return None,None
def rep(n,T):
    a=T[T.d<"2021-01-01"]; b=T[T.d>="2021-01-01"]; x=T[T.d.dt.year!=2025]
    print(f"{n:30s} {len(T):5d}건 평균 {T.R.mean():+.2f}R 25제외 {x.R.mean():+.2f}R | 16~20 {a.R.mean():+.2f}R({len(a)}) 21~ {b.R.mean():+.2f}R({len(b)}) 승률 {(T.R>0).mean():.0%} 1회 {T.ret.mean()*100:+.2f}%",flush=True)
D_=lambda r:idx[r["j"]-1]
rep("0 지금",run())
rep("A SPY 200일선 위·50>200",run(lambda r:bool(spy_up[D_(r)])))
rep("A2 SPY 50일선 위",run(lambda r:bool(spy50[D_(r)])))
rep("A3 200일선 위 종목 50%↑",run(lambda r:breadth[D_(r)]>=0.5))
rep("A4 200일선 위 종목 60%↑",run(lambda r:breadth[D_(r)]>=0.6))
rep("B 마지막 흔들림 6% 이하",run(lambda r:r["dep"][-1]<=6))
rep("B2 흔들림 3번 이상",run(lambda r:len(r["dep"])>=3))
rep("C 종가 확인 돌파(종가 매수)",run(close_entry=True))
rep("E1 청산 10일 최저가",run(rule="lo10"))
rep("E2 청산 50일선 종가 이탈",run(rule="ma50"))
rep("E3 청산 10일선 종가 이탈",run(rule="ma10"))
rep("E4 2R 뒤 본전 손절",run(rule="be2R"))
rep("E5 3R 목표 익절",run(rule="t3R"))
rep("A+E2",run(lambda r:bool(spy_up[D_(r)]),rule="ma50"))
rep("A3+E2",run(lambda r:breadth[D_(r)]>=0.5,rule="ma50"))
