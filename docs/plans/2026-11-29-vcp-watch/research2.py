import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; exec(open(S+"/research.py").read().split("# ── 쿨라매기")[0])   # 데이터·SLIP
Q=pd.read_pickle(S+"/res_q.pkl"); Vv=pd.read_pickle(S+"/res_v.pkl")
# 큰 매매
for name,T in (("쿨라매기",Q),("VCP",Vv)):
    x=T[T.buy.dt.year>=2024].sort_values("ret",ascending=False).head(5)
    print(name,"가장 큰 5건:",[(r.t,str(r.buy.date()),f"{r.ret*100:+.0f}%") for r in x.itertuples()])
# 순서 운: 같은 날 신호를 무작위로 섞어 200번
C_=C
def port(T,y,slots,rng):
    days=idx[idx.year==y]; x=T[T.buy.dt.year==y].copy(); x["k"]=rng.random(len(x)); x=x.sort_values(["buy","k"])
    ev={}
    for r in x.itertuples(): ev.setdefault(r.buy,[]).append(r)
    cash=1.0; pos=[]
    for d in days:
        pos2=[]
        for p in pos:
            if p[2] is not None and p[2]<=d: cash+=p[1]*p[3]
            else: pos2.append(p)
        pos=pos2
        val=cash+sum(p[1]*C_.at[d,p[0]] for p in pos if not np.isnan(C_.at[d,p[0]]))
        for r in ev.get(d,[]):
            if len(pos)>=slots: continue
            amt=min(cash,val/slots)
            if amt<=0: continue
            cash-=amt; pos.append((r.t,amt/r.px,(r.sell if r.sell is not None and r.sell.year==y else None),r.out))
    return cash+sum(p[1]*C_.at[days[-1],p[0]] for p in pos if not np.isnan(C_.at[days[-1],p[0]]))-1
rng=np.random.default_rng(7)
spyr={2024:24.9,2025:17.7,2026:5.9}
for slots in (10,20):
    print(f"\n[계좌 {slots}칸 · 같은 날 순서 무작위 200번 — 1년 수익 10%·50%·90% 지점, SPY보다 나은 비율]")
    for name,T in (("쿨라매기",Q),("VCP",Vv),("두 탭 합침",pd.concat([Q,Vv]))):
        line=[]
        for y in (2024,2025,2026):
            r=np.array([port(T,y,slots,rng) for _ in range(200)])*100
            line.append(f"{y} {np.percentile(r,10):+.0f}% / {np.median(r):+.0f}% / {np.percentile(r,90):+.0f}% (SPY보다 나음 {np.mean(r>spyr[y]):.0%})")
        print(f" {name:8s} | "+" | ".join(line))
