import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]
src=open(S+"/bt_pit.py").read().split("f=lambda T")[0]
exec(src)
f=lambda T:T[T.d>="2016-01-01"]
smed=0.046
R={"qul_rand":[], "vcp_rand":[]}
for seed in range(5):
    rng=np.random.default_rng(100+seed)
    R["qul_rand"].append(f(sim_q("rand"))); R["vcp_rand"].append(f(sim_rand_trend(smed)))
def agg(Ts):
    a=lambda fn: float(np.mean([fn(T) for T in Ts]))
    return dict(avg=a(lambda T:T.R.mean()), ex25=a(lambda T:T[T.d.dt.year!=2025].R.mean()), win=a(lambda T:(T.R>0).mean()),
                recent=a(lambda T:T[T.d.dt.year>=2021].R.mean()), ret=a(lambda T:T.ret.mean()),
                spread=(min(T[T.d.dt.year!=2025].R.mean() for T in Ts), max(T[T.d.dt.year!=2025].R.mean() for T in Ts)))
for k in R: print(k, {x:(round(v,3) if isinstance(v,float) else tuple(round(z,2) for z in v)) for x,v in agg(R[k]).items()})
rng=np.random.default_rng(1)
for k in ("qul","vcp"):
    T=pd.read_pickle(S+f"/pit_{k}_pit.pkl"); x=T[T.d.dt.year!=2025].R.values
    bs=[rng.choice(x,len(x)).mean() for _ in range(2000)]
    print(k,"2025 제외 평균 95% 범위", np.round(np.percentile(bs,[2.5,97.5]),2), "· 2021~ ", round(T[T.d.dt.year>=2021].R.mean(),2), "· 건수 2021~", (T.d.dt.year>=2021).sum())
