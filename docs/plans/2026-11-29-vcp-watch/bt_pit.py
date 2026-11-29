# 2016~ 백테스트를 '산 날(조건을 채운 날) S&P 500에 있던 종목만'으로 다시 — 쿨라매기·VCP·각 아무 날 기준선
import sys, json, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
PIT=len(sys.argv)<3          # 인자 'old'를 주면 예전 방식(지금 명단 그대로)
if not PIT: M[:]=True
Cm=C.where(M)
lo20=L.rolling(20).min().shift(1)
# 쿨라매기 (hy_bt.py sp500 정의, 순위는 그날 구성 종목끼리)
r1,r3,r6=Cm/Cm.shift(21)-1,Cm/Cm.shift(63)-1,Cm/Cm.shift(126)-1
top=pd.concat([x.rank(axis=1,pct=True) for x in (r1,r3,r6)]).groupby(level=0).max()>=0.98
run=C/C.rolling(126).min()-1>=.30; s10,s20=C.rolling(10).mean(),C.rolling(20).mean()
above=(C>s10)&(C>s20)&(s10>s20)
tight=(H.rolling(10).max()-L.rolling(10).min())/C<.6*((H.rolling(20).max()-L.rolling(20).min())/C).shift(10)
hl=L.rolling(10).min()>L.rolling(20).min().shift(10); pv10=H.rolling(10).max(); near=C/pv10-1>-.08
adr=(H/L-1).rolling(20).mean()
TR=np.maximum(H-L,np.maximum((H-C.shift()).abs(),(L-C.shift()).abs())); N=TR.ewm(alpha=1/20,adjust=False).mean()
base=C.notna()&(adr>=.03)&M; kq=top&run&above&tight&hl&near&base
rng=np.random.default_rng(3)
def sim_q(kind):
    out=[]; p_rand=float(kq.values.mean())*3
    for t in C.columns:
        o,h,l,c=(x[t].values for x in (O,H,L,C)); nn_,sm,l20,pv,sig,ok=N[t].values,s10[t].values,lo20[t].values,pv10[t].values,kq[t].values,base[t].values
        n=len(c); i=130
        while i<n-1:
            ent=None
            if kind=="kq":
                if sig[i]:
                    for j in range(i+1,min(i+6,n)):
                        if h[j]>pv[i]: ent=(j,max(pv[i],o[j])); break
                        if c[j]<sm[j]: break
            elif ok[i] and rng.random()<p_rand: ent=(i,o[i])
            if not ent or np.isnan(nn_[ent[0]-1]): i+=1; continue
            j,px=ent; nn=nn_[j-1]; px*=1+SLIP; stop=px-2*nn
            if l[j]<=stop: out.append((idx_[j],-1-SLIP*px/(2*nn),-(2*nn)/px-SLIP)); i=j+1; continue
            k,ex=j+1,None
            while k<n:
                if l[k]<=stop: ex=min(o[k],stop); break
                if l[k]<l20[k]: ex=min(o[k],l20[k]); break
                k+=1
            if ex is None: break
            ex*=1-SLIP; out.append((idx_[j],(ex-px)/(2*nn),ex/px-1)); i=k+1
    return pd.DataFrame(out,columns=["d","R","ret"])
idx_=C.index
def sim_v():
    trend,dry,_,v50=vw.frames(H,L,C,V); tr=trend&M; out=[]; I=len(C)-1
    for t in C.columns:
        o,h,l,c,v=(x[t].to_numpy(dtype=float) for x in (O,H,L,C,V))
        for r in vw.scan(o,h,l,c,v,tr[t].to_numpy(),dry[t].to_numpy(),lo20[t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I)[0]:
            if r["ex_i"] is None: continue
            px=r["entry"]*(1+SLIP); ex=r["ex"]*(1-SLIP); risk=px-r["stop"]
            out.append((idx_[r["j"]],(ex-px)/risk,ex/px-1,risk/px))
    return pd.DataFrame(out,columns=["d","R","ret","stoppct"])
def sim_rand_trend(stoppct,p=0.01):
    trend,_,_,_=vw.frames(H,L,C,V); filt=trend&M; out=[]
    for t in C.columns:
        o,l,ok,l20=O[t].values,L[t].values,filt[t].values,lo20[t].values; n=len(o); i=260
        while i<n-1:
            if not(ok[i] and rng.random()<p): i+=1; continue
            e=i+1; px=o[e]*(1+SLIP); stop=px*(1-stoppct)
            if l[e]<=stop: out.append((idx_[e],-1,-stoppct)); i=e+1; continue
            for k in range(e+1,n):
                if l[k]<=stop: ex=min(o[k],stop); break
                if l[k]<l20[k]: ex=min(o[k],l20[k]); break
            else: break
            ex*=1-SLIP; out.append((idx_[e],(ex-px)/(px-stop),ex/px-1)); i=k+1
    return pd.DataFrame(out,columns=["d","R","ret"])
f=lambda T:T[T.d>="2016-01-01"]
Q=f(sim_q("kq")); QR=f(sim_q("rand")); Vv=f(sim_v()); smed=float(Vv.stoppct.median()); VR=f(sim_rand_trend(smed))
def summ(T):
    x=T[T.d.dt.year!=2025]; r=T[T.d.dt.year>=2021]
    return dict(n=len(T),avg=T.R.mean(),ex25=x.R.mean(),win=(T.R>0).mean(),ret=T.ret.mean(),recent=r.R.mean(),
                top5=T.R[T.R<T.R.quantile(.95)].mean())
out={"mode":"pit" if PIT else "old","stop_median":smed}
for k,T in (("qul",Q),("qul_rand",QR),("vcp",Vv),("vcp_rand",VR)):
    out[k]=summ(T); out[k+"_year"]={int(y):(round(g.R.mean(),2),len(g),round((g.R>0).mean(),2)) for y,g in T.groupby(T.d.dt.year)}
    T.to_pickle(S+f"/pit_{k}_{out['mode']}.pkl")
json.dump(out,open(S+f"/pit_{out['mode']}.json","w"),default=float,indent=1)
for k in ("qul","qul_rand","vcp","vcp_rand"):
    s=out[k]; print(f"{k:9s} {s['n']:5d}건 평균 {s['avg']:+.2f}R 2025제외 {s['ex25']:+.2f}R 2021~ {s['recent']:+.2f}R 승률 {s['win']:.0%} 한번수익 {s['ret']*100:+.2f}% 상위5%뺌 {s['top5']:+.2f}R")
print("VCP 손절폭 중앙", round(smed*100,1))
