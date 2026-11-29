import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; exec(open(S+"/research2.py").read().split("# 큰 매매")[0])
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
def inidx(T): return T[[b>=add.get(t,pd.Timestamp("1900-01-01")) for t,b in zip(T.t,T.buy)]]
Qi,Vi=inidx(Q),inidx(Vv)
print(f"편입 전 매수 제외: 쿨라매기 {len(Q[Q.buy.dt.year>=2024])}→{len(Qi[Qi.buy.dt.year>=2024])}건, VCP {len(Vv[Vv.buy.dt.year>=2024])}→{len(Vi[Vi.buy.dt.year>=2024])}건 (2024~)")
exec(open(S+"/research2.py").read().split("# 순서 운: 같은 날 신호를 무작위로 섞어 200번")[1].split("rng=np.random")[0])   # port()
spyr={2024:24.9,2025:17.7,2026:5.9}; rng=np.random.default_rng(7)
def st(T,y):
    x=T[T.buy.dt.year==y]; w=x.ret>0
    return f"{len(x)}번 · 승률 {w.mean():.0%} · 평균 {x.ret.mean()*100:+.1f}% (중앙 {x.ret.median()*100:+.1f}%) · 이긴 평균 {x.ret[w].mean()*100:+.1f}% / 진 평균 {x.ret[~w].mean()*100:+.1f}%"
for name,T in (("쿨라매기",Qi),("VCP",Vi),("두 탭 합침",pd.concat([Qi,Vi]))):
    print(f"\n=== {name} (산 날 S&P 500에 있던 종목만) ===")
    for y in (2024,2025,2026):
        r10=np.array([port(T,y,10,rng) for _ in range(200)])*100
        r20=np.array([port(T,y,20,rng) for _ in range(100)])*100
        print(f"{y}: {st(T,y) if name!='두 탭 합침' else ''}")
        print(f"      계좌 10칸 중앙 {np.median(r10):+.0f}% (범위 {np.percentile(r10,10):+.0f}~{np.percentile(r10,90):+.0f}%) · 20칸 중앙 {np.median(r20):+.0f}% | SPY {spyr[y]:+.1f}%")
