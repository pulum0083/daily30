# hy_bt.py(sp500, 20일 최저가 청산)와 같은 규칙 + 진입 시점 미너비니 속성 기록
import sys, numpy as np, pandas as pd
S=sys.argv[1]; SLIP=0.001
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
r1,r3,r6=C/C.shift(21)-1,C/C.shift(63)-1,C/C.shift(126)-1
top=pd.concat([x.rank(axis=1,pct=True) for x in (r1,r3,r6)]).groupby(level=0).max()>=0.98
run=C/C.rolling(126).min()-1>=.30
s10,s20=C.rolling(10).mean(),C.rolling(20).mean()
above=(C>s10)&(C>s20)&(s10>s20)
tight=(H.rolling(10).max()-L.rolling(10).min())/C<.6*((H.rolling(20).max()-L.rolling(20).min())/C).shift(10)
hl=L.rolling(10).min()>L.rolling(20).min().shift(10)
pv10=H.rolling(10).max(); near=C/pv10-1>-.08
adr=(H/L-1).rolling(20).mean()
TR=np.maximum(H-L,np.maximum((H-C.shift()).abs(),(L-C.shift()).abs()))
N=TR.ewm(alpha=1/20,adjust=False).mean(); lo20=L.rolling(20).min().shift(1)
base=C.notna()&(adr>=.03); kq=top&run&above&tight&hl&near&base
s200=C.rolling(200).mean(); up200=(C>s200)&(s200>s200.shift(21))
hi52=H.rolling(252).max(); fromhi=C/hi52-1
vavg=V.rolling(50).mean().shift(1)
rng=np.random.default_rng(3); p_rand=float(kq.values.mean())*3
def sim(kind):
    out=[]
    for t in C.columns:
        o,h,l,c=(x[t].values for x in (O,H,L,C)); nn_,sm,l20,pv,sig,ok=N[t].values,s10[t].values,lo20[t].values,pv10[t].values,kq[t].values,base[t].values
        u2,fh,v,va=up200[t].values,fromhi[t].values,V[t].values,vavg[t].values
        n=len(c); i=260
        while i<n-1:
            ent=None; k=i
            if kind=="kq":
                if sig[i]:
                    for j in range(i+1,min(i+6,n)):
                        if h[j]>pv[i]: ent=(j,max(pv[i],o[j])); break
                        if c[j]<sm[j]: break
            elif ok[i] and rng.random()<p_rand: ent=(i,o[i])
            if not ent or np.isnan(nn_[ent[0]-1]): i+=1; continue
            j,px=ent; nn=nn_[j-1]; px*=1+SLIP; stop=px-2*nn
            feat=dict(t=t,d=C.index[j],up200=bool(u2[k]),fromhi=fh[k],stoppct=2*nn/px,volx=(v[j]/va[j] if va[j] else np.nan))
            if l[j]<=stop: out.append(feat|dict(R=-1-SLIP*px/(2*nn))); i=j+1; continue
            kk,ex=j+1,None
            while kk<n:
                if l[kk]<=stop: ex=min(o[kk],stop); break
                if l[kk]<l20[kk]: ex=min(o[kk],l20[kk]); break
                kk+=1
            if ex is None: break
            ex*=1-SLIP; out.append(feat|dict(R=(ex-px)/(2*nn))); i=kk+1
    T=pd.DataFrame(out); T=T[T.d>="2016-01-01"]; return T
def rep(name,T):
    x=T[T.d.dt.year!=2025]
    return f"{name:34s} {len(T):5d}건  평균 {T.R.mean():+.2f}R  2025제외 {x.R.mean():+.2f}R  승률 {(T.R>0).mean():.0%}"
K=sim("kq"); Rn=sim("rand")
print(rep("지금 규칙(쿨라매기) 전체",K))
mv=lambda T:T[T.up200&(T.fromhi>=-0.25)&(T.stoppct<=0.10)]
for nm,f in [("+200일선 위·상승",lambda T:T[T.up200]),("+52주 고점 25% 안",lambda T:T[T.fromhi>=-0.25]),
             ("+손절 폭 10% 이하",lambda T:T[T.stoppct<=0.10]),("+손절 폭 10% 초과(빠지는 쪽)",lambda T:T[T.stoppct>0.10]),
             ("+미너비니 3조건 모두",mv),("+3조건 + 거래량 1.5배↑",lambda T:mv(T)[mv(T).volx>=1.5]),
             ("+3조건 + 거래량 1.5배 미만",lambda T:mv(T)[mv(T).volx<1.5])]:
    print(rep(nm,f(K)))
print(rep("아무 날 매수",Rn)); print(rep("아무 날 + 미너비니 3조건",mv(Rn)))
print("손절 폭 분포(지금 규칙):", K.stoppct.describe(percentiles=[.25,.5,.75]).round(3).to_dict())
print("--- 거래량 배수 (지금 규칙 전체, 미너비니 조건 없이) ---")
for lo,hi in [(0,1),(1,1.5),(1.5,2),(2,99)]:
    x=K[(K.volx>=lo)&(K.volx<hi)]; print(rep(f"돌파일 거래량 {lo}~{hi}배",x))
for a,b in [("2016","2020"),("2021","2026")]:
    x=K[(K.d>=a)&(K.d<=b+"-12-31")]
    print(a,b, rep("  1.5배↑",x[x.volx>=1.5]), "|", rep("1.5배 미만",x[x.volx<1.5]))
print("--- 지금 규칙: 한 번 수익(%) ---")
K["ret"]=K.R*K.stoppct; x=K[K.d.dt.year!=2025]; print(f"지금 규칙 한 번 수익 {K.ret.mean()*100:+.2f}% (2025제외 {x.ret.mean()*100:+.2f}%)")
V_=pd.read_pickle(S+"/vcp_pivot.pkl")
m=V_.merge(K[["t","d"]],on="t",suffixes=("","_k")); m=m[(m.d-m.d_k).abs()<=pd.Timedelta(days=7)]
print(f"겹침: VCP {len(V_)}건 중 지금 규칙과 같은 종목·1주 안 돌파 {m[['t','d']].drop_duplicates().shape[0]}건, 지금 규칙 {len(K)}건 중 {m[['t','d_k']].drop_duplicates().shape[0]}건")
