# VCP 규칙에 미너비니 조건을 하나씩 더해 같은 방식(산 날 구성 종목)으로 성적 비교
import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
idx=C.index; lo20=L.rolling(20).min().shift(1)
trend,dry,_,v50=vw.frames(H,L,C,V)
s50,s150,s200=C.rolling(50).mean(),C.rolling(150).mean(),C.rolling(200).mean()
tmpl=(C>s150)&(C>s50)&(s150>s200)&(s50>s150)
Cm=C.where(M)
rs=(0.4*(Cm/Cm.shift(63))+0.2*(Cm/Cm.shift(126))+0.2*(Cm/Cm.shift(189))+0.2*(Cm/Cm.shift(252))).rank(axis=1,pct=True)
rs70=rs>=0.70
def run(tr, volmin=None, maxstop=0.10, entry_close=False):
    vw.MAX_STOP=maxstop; out=[]; I=len(C)-1
    for t in C.columns:
        o,h,l,c,v=(x[t].to_numpy(dtype=float) for x in (O,H,L,C,V))
        trades,_=vw.scan(o,h,l,c,v,tr[t].to_numpy(),dry[t].to_numpy(),lo20[t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I,min_volx=volmin) if volmin else vw.scan(o,h,l,c,v,tr[t].to_numpy(),dry[t].to_numpy(),lo20[t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I)
        for r in trades:
            if r["ex_i"] is None: continue
            ent=r["entry"]
            if entry_close:
                ent=c[r["j"]]
                if r["state"]=="stop" and r["ex_i"]==r["j"]: continue  # 종가에 사면 그날 손절은 없다 — 근사로 뺌
            px=ent*(1+SLIP); ex=r["ex"]*(1-SLIP); risk=px-r["stop"]
            if risk<=0: continue
            out.append((idx[r["j"]],(ex-px)/risk,ex/px-1,risk/px))
    T=pd.DataFrame(out,columns=["d","R","ret","sp"]); return T[T.d>="2016-01-01"]
def rep(n,T):
    x=T[T.d.dt.year!=2025]; r=T[T.d.dt.year>=2021]
    yr={int(y):round(g.R.mean(),2) for y,g in T.groupby(T.d.dt.year)}
    print(f"{n:28s} {len(T):5d}건 평균 {T.R.mean():+.2f}R 25제외 {x.R.mean():+.2f}R 21~ {r.R.mean():+.2f}R 승률 {(T.R>0).mean():.0%} 1회 {T.ret.mean()*100:+.2f}% 손절중앙 {T.sp.median()*100:.1f}%", flush=True)
    return yr
base=trend&M
V_={}
V_["0 지금"]=run(base)
V_["1 +150일선·50일선 정렬"]=run(base&tmpl)
V_["2 +RS 70"]=run(base&rs70)
V_["3 +돌파량 1.4배"]=run(base,volmin=1.4)
V_["4 손절 최대 8%"]=run(base,maxstop=0.08)
V_["5 1+2"]=run(base&tmpl&rs70)
V_["6 1+2+3"]=run(base&tmpl&rs70,volmin=1.4)
V_["7 1+2+3+4"]=run(base&tmpl&rs70,volmin=1.4,maxstop=0.08)
V_["8 1+2+4"]=run(base&tmpl&rs70,maxstop=0.08)
V_["6c 1+2+3 종가 매수"]=run(base&tmpl&rs70,volmin=1.4,entry_close=True)
for k,T in V_.items(): rep(k,T)
pd.to_pickle(V_,S+"/variants.pkl")
