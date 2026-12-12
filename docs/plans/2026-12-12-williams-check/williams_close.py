# 윌리엄스 규칙 시험 — 산 날 손절을 종가 기준(확실한 경우만)으로 세고 비용 유무를 나눈 판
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
    if (entry_day is True and l[j]<=stop) or (entry_day=="c" and c[j]<=stop): return (stop*(1-SLIP)-px)/(px-stop),True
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

base=SLIP
for slip in (0.001,0.0):
    SLIP=slip; print("== 비용",slip)
    for name,B in (("VCP",vb),("쿨라매기",qb)):
        for lab,how,half in (("지금","trend",0),("손절=전날폭 절반","trend",1),("처음 이익 난 시가","open",0),("둘 다","open",1)):
            rows=[]
            for t,j,px,st,pv,i in B:
                px=px/1.001*(1+SLIP); x=px-.5*(A[t][1][j-1]-A[t][2][j-1]) if half else st
                q=leave(*A[t],j,px,x,how,"c" if half else True)
                if q: rows.append((idx[j],*q))
            rep(name+" "+lab,rows)
    rows=[]
    for t in C.columns:
        o,h,l,c,l20=A[t]; ok=tr[t].values
        for j in range(260,I+1):
            rg=h[j-1]-l[j-1]; trg=o[j]+.5*rg
            if ok[j-1] and rg>0 and h[j]>=trg:
                q=leave(o,h,l,c,l20,j,trg*(1+SLIP),trg-.5*rg,"open","c")
                if q: rows.append((idx[j],*q))
    rep("문서 그대로(추세 종목 전체)",rows)
