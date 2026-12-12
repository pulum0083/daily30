# 윌리엄스 문서의 규칙을 돌파 관찰 목록 매수에 하나씩 바꿔 끼운 시험
import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001; sys.path.insert(0,"scripts"); import vcp_watch as vw
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
add=pd.read_pickle(S+"/added.pkl").set_index("t").added
M=pd.DataFrame({t:(C.index>=add.get(t,pd.Timestamp("1900-01-01"))) for t in C.columns},index=C.index)
idx=C.index; I=len(C)-1; lo20=L.rolling(20).min().shift(1)
trend,dry,_,v50=vw.frames(H,L,C,V); tr=trend&M
# 쿨라매기 조건(bt_pit.py 그대로)
Cm=C.where(M)
top=pd.concat([(Cm/Cm.shift(k)-1).rank(axis=1,pct=True) for k in (21,63,126)]).groupby(level=0).max()>=0.98
s10,s20=C.rolling(10).mean(),C.rolling(20).mean()
tight=(H.rolling(10).max()-L.rolling(10).min())/C<.6*((H.rolling(20).max()-L.rolling(20).min())/C).shift(10)
pv10=H.rolling(10).max(); adr=(H/L-1).rolling(20).mean()
TR=np.maximum(H-L,np.maximum((H-C.shift()).abs(),(L-C.shift()).abs())); N=TR.ewm(alpha=1/20,adjust=False).mean()
kq=top&(C/C.rolling(126).min()-1>=.30)&(C>s10)&(C>s20)&(s10>s20)&tight&(L.rolling(10).min()>L.rolling(20).min().shift(10))&(C/pv10-1>-.08)&(adr>=.03)&M
A={t:tuple(x[t].to_numpy(dtype=float) for x in (O,H,L,C,lo20)) for t in C.columns}
def leave(o,h,l,c,l20,j,px,stop,how="trend",entry_day=True):
    """(R, 손절 여부). how: trend=20일 최저가, open=처음 이익 난 시가"""
    if px<=stop or np.isnan(stop): return None
    if entry_day and l[j]<=stop: return (stop*(1-SLIP)-px)/(px-stop),True
    for k in range(j+1,len(c)):
        if np.isnan(o[k]): continue
        if how=="open" and o[k]*(1-SLIP)>px: return (o[k]*(1-SLIP)-px)/(px-stop),False
        if l[k]<=stop: return (min(o[k],stop)*(1-SLIP)-px)/(px-stop),True
        if how=="trend" and l[k]<l20[k]: return (min(o[k],l20[k])*(1-SLIP)-px)/(px-stop),False
    return None
# 매수 목록
vb,qb,sg=[],[],[]
for t in C.columns:
    o,h,l,c,l20=A[t]
    tt=vw.scan(o,h,l,c,V[t].to_numpy(dtype=float),tr[t].to_numpy(),dry[t].to_numpy(),l20,v50[t].to_numpy(dtype=float),I)[0]
    for r in tt:
        if r["ex_i"] is not None: vb.append((t,r["j"],r["entry"]*(1+SLIP),r["stop"],r["pivot"],r["i"]))
    sig,pv,sm,nn=kq[t].values,pv10[t].values,s10[t].values,N[t].values; i=130
    while i<I:
        hit=None
        if sig[i]:
            for j in range(i+1,min(i+6,I+1)):
                if h[j]>pv[i]: hit=j;break
                if c[j]<sm[j]: break
        if hit is None: i+=1; continue
        j=hit; px=max(pv[i],o[j])*(1+SLIP); stop=px-2*nn[j-1]; qb.append((t,j,px,stop,pv[i],i))
        e=j
        if l[j]>stop:
            e=None
            for k in range(j+1,I+1):
                if l[k]<=stop or l[k]<l20[k]: e=k;break
            if e is None: qb.pop(); break
        i=e+1
def rep(n,rows):
    T=pd.DataFrame(rows,columns=["d","R","st"]); T=T[T.d>="2016-01-01"]; x=T[T.d.dt.year!=2025]
    a=T[T.d.dt.year<=2020]; b=T[T.d.dt.year>=2021]
    print(f"{n:46s}{len(T):7d}건 평균 {T.R.mean():+.2f} 25제외 {x.R.mean():+.2f} | 16~20 {a.R.mean():+.2f} 21~ {b.R.mean():+.2f} | 이긴 {(T.R>0).mean():.0%} 최대손실 {T.R.min():.1f}R",flush=True); return T
res={}
for name,B in (("VCP",vb),("쿨라매기",qb)):
    def go(lab,fn):
        rows=[]
        for b in B:
            q=fn(*b)
            if q: rows.append((idx[b[1]],*q))
        res[name,lab]=rep(name+" "+lab,rows)
    half=lambda t,j,px,k=.5:px-k*(A[t][1][j-1]-A[t][2][j-1])
    go("0 지금",lambda t,j,px,st,pv,i:leave(*A[t],j,px,st))
    go("1 처음 이익 난 시가에 팔기",lambda t,j,px,st,pv,i:leave(*A[t],j,px,st,"open"))
    go("2 손절=전날폭 절반(산 날도 손절 셈)",lambda t,j,px,st,pv,i:leave(*A[t],j,px,half(t,j,px)))
    go("2' 같음, 산 날 손절 안 셈(유리한 가정)",lambda t,j,px,st,pv,i:leave(*A[t],j,px,half(t,j,px),"trend",False))
    go("3 손절·익절 둘 다 문서대로",lambda t,j,px,st,pv,i:leave(*A[t],j,px,half(t,j,px),"open"))
    go("3' 같음, 산 날 손절 안 셈",lambda t,j,px,st,pv,i:leave(*A[t],j,px,half(t,j,px),"open",False))
    go("4 시가가 이미 기준선 위면 건너뜀",lambda t,j,px,st,pv,i:leave(*A[t],j,px,st) if A[t][0][j]<=pv else None)
    go("4b (건너뛴 것만)",lambda t,j,px,st,pv,i:leave(*A[t],j,px,st) if A[t][0][j]>pv else None)
    for k in (.5,1.0):
        def f(t,j,px,st,pv,i,k=k):
            o,h,l,c,_=A[t]; trg=max(pv,o[j]+k*(h[j-1]-l[j-1]))
            return leave(*A[t],j,trg*(1+SLIP),st if name=="VCP" else trg*(1+SLIP)-(px-st)) if h[j]>=trg else None
        go(f"5 기준선 + 시가+전날폭×{k}도 넘어야",f)
# 문서 규칙 그대로: 상승 추세 S&P 500 종목 전부
for ed in (True,False):
    rows=[]
    for t in C.columns:
        o,h,l,c,l20=A[t]; ok=tr[t].values; j=260
        for j in range(260,I+1):
            if not ok[j-1]: continue
            rg=h[j-1]-l[j-1]; trg=o[j]+.5*rg
            if h[j]>=trg and rg>0:
                px=trg*(1+SLIP); q=leave(o,h,l,c,l20,j,px,trg-.5*rg,"open",ed)
                if q: rows.append((idx[j],*q))
    res["문서",ed]=rep("문서 그대로(추세 종목 전체)"+("" if ed else " 산 날 손절 안 셈"),rows)
print("\n손실이 1R보다 컸던 비율")
for n in ("VCP","쿨라매기"):
    T=res[n,"0 지금"]; s=T[T.st]; 
    print(n,"손절",len(s),"전체",len(T),"| -1.1R 미만",(T.R<-1.1).sum(),"-1.5R 미만",(T.R<-1.5).sum(),"-2R 미만",(T.R<-2).sum(),"최대",round(T.R.min(),2),"| 손절 평균",round(s.R.mean(),2),"전체 손실 평균",round(T.R[T.R<0].mean(),2))
    w=(T.sort_values("d").R>0).values; m=cur=0
    for x in w: cur=0 if x else cur+1; m=max(m,cur)
    print("  연속 손실 최장",m,"· 이익 상위 5% 빼면 평균",round(T.R[T.R<T.R.quantile(.95)].mean(),2))
pd.to_pickle(res,S+"/w.pkl")
