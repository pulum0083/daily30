import sys, numpy as np, pandas as pd
sys.argv=[sys.argv[0],sys.argv[1]]; S=sys.argv[1]
exec(open(S+"/base.py").read().split("def rep")[0])   # rand()·데이터 재사용
def rep(n,T):
    return f"{n:30s} {len(T):5d}건 평균 {T.R.mean():+.2f}R  승률 {(T.R>0).mean():.0%}  한 번 수익 {T.ret.mean()*100:+.2f}%  중앙값 {T.R.median():+.2f}R"
R46=rand(tmpl,0.046,0.01); R53=rand(tmpl,0.053,0.01)
Vp=pd.read_pickle(S+"/vcp_pivot.pkl"); Vn=pd.read_pickle(S+"/vcp_nextopen.pkl")
for a,b,lab in [("2016","2020","2016~2020"),("2021","2026","2021~2026"),("2021","2024","2021~2024"),("2026","2026","2026")]:
    f=lambda T:T[(T.d>=a)&(T.d<=b+"-12-31")]
    print(f"[{lab}]"); print(rep(" VCP 피벗",f(Vp))); print(rep(" 아무 날(추세, 손절4.6%)",f(R46)))
    print(rep(" VCP 거래량확인·다음날시가",f(Vn))); print(rep(" 아무 날(추세, 손절5.3%)",f(R53)))
print("[해마다] VCP 피벗 vs 아무 날")
for y in range(2016,2027):
    a=Vp[Vp.d.dt.year==y].R; b=R46[R46.d.dt.year==y].R
    print(f" {y}: VCP {a.mean():+.2f}R({len(a)}) 아무날 {b.mean():+.2f}R({len(b)})")
