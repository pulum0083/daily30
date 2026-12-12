# 막대 위치(손절선 0% ~ 기준선 100%)별로 그 뒤 돌파·성적이 달랐는지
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

rows=[]
def add(name,t,i,pv,st,hit,res):
    o,h,l,c,_=A[t]; f=(c[i]-st)/(pv-st); fw=c[i+20]/c[i]-1 if i+20<=I else np.nan
    rows.append((name,t,idx[i],f,hit,res,fw))
for t in C.columns:
    o,h,l,c,l20=A[t]; T_,d_=tr[t].values,dry[t].values
    piv,up,ext,exi=[],True,0.0,0
    for i in range(1,I+1):
        if np.isnan(h[i]): continue
        if up:
            if h[i]>ext: ext,exi=h[i],i
            elif l[i]<=ext*.97: piv.append(("H",exi,ext)); up=False; ext,exi=l[i],i
        else:
            if l[i]<ext: ext,exi=l[i],i
            elif h[i]>=ext*1.03: piv.append(("L",exi,ext)); up=True; ext,exi=h[i],i
        if not(T_[i] and d_[i]) or i+5>I: continue
        s=vw.signal_at(piv,up,ext,exi,i,c[i])
        if not s: continue
        st=s["floor"]*.995
        if (s["pivot"]-st)/s["pivot"]>.08: continue
        j=None
        for k in range(i+1,i+6):
            if l[k]<s["floor"]: break
            if h[k]>s["pivot"]: j=k;break
        q=leave(o,h,l,c,l20,j,max(s["pivot"],o[j])*(1+SLIP),st) if j else None
        add("VCP",t,i,s["pivot"],st,j is not None,q[0] if q else np.nan)
    sig,pv,sm,nn=kq[t].values,pv10[t].values,s10[t].values,N[t].values
    for i in np.where(sig)[0]:
        if i+5>I: continue
        j=None
        for k in range(i+1,i+6):
            if h[k]>pv[i]: j=k;break
            if c[k]<sm[k]: break
        q=None
        if j: px=max(pv[i],o[j])*(1+SLIP); q=leave(o,h,l,c,l20,j,px,px-2*nn[j-1])
        add("쿨라매기",t,i,pv[i],pv[i]-2*nn[i],j is not None,q[0] if q else np.nan)
T=pd.DataFrame(rows,columns=["n","t","d","f","hit","R","fw"]); T=T[T.d>="2016-01-01"]
def show(g):
    r=g.R.dropna(); a=g[g.d.dt.year<=2020].R.dropna(); b=g[g.d.dt.year>=2021].R.dropna(); x=g[g.d.dt.year!=2025].R.dropna()
    return f"{len(g):5d}일 {g.t.nunique():4d}종목 | 5일 안 돌파 {g.hit.mean():.0%} | 돌파 뒤 이긴 {(r>0).mean():.0%} 평균 {r.mean():+.2f} 25제외 {x.mean():+.2f} 16~20 {a.mean():+.2f}({(a>0).mean():.0%}) 21~ {b.mean():+.2f}({(b>0).mean():.0%}) n={len(r)} | 20일 뒤 오름 {(g.fw.dropna()>0).mean():.0%} 평균 {g.fw.mean()*100:+.1f}%"
for n,g in T.groupby("n"):
    print(n,"전체",show(g))
    for lo,hi in ((-9,.2),(.2,.4),(.4,.6),(.6,.8),(.8,1.01)):
        print(f"  막대 {max(lo,0):.0%}~{min(hi,1):.0%}",show(g[(g.f>=lo)&(g.f<hi)]))
base=tr.values; fw=(C.shift(-20)/C-1).values; m=(idx>="2016-01-01")[:,None]&base&~np.isnan(fw)
print("같은 추세 종목 아무 날: 20일 뒤 오름",round((fw[m]>0).mean(),3),"평균",round(fw[m].mean()*100,2))
# 돌파한 날 종가가 기준선 위였나 — 산 가격 기준 성적과, 그날 종가에 샀다면
for n,B in (("VCP",vb),("쿨라매기",qb)):
    out=[]
    for t,j,px,st,pv,i in B:
        o,h,l,c,l20=A[t]
        if l[j]<=st: continue
        q=leave(o,h,l,c,l20,j,px,st); cl=c[j]*(1+SLIP); p=leave(o,h,l,c,l20,j,cl,st,"trend",False) if cl>st else None
        if q: out.append((idx[j],c[j]>=pv,q[0],p[0] if p else np.nan,c[j+20]/c[j]-1 if j+20<=I else np.nan))
    X=pd.DataFrame(out,columns=["d","up","R","Rc","fw"]); X=X[X.d>="2016-01-01"]
    for u,g in X.groupby("up"):
        a,b=g[g.d.dt.year<=2020],g[g.d.dt.year>=2021]
        print(n,"종가 기준선","위" if u else "아래",len(g),f"이긴 {(g.R>0).mean():.0%} 평균 {g.R.mean():+.2f} 16~20 {a.R.mean():+.2f}({(a.R>0).mean():.0%}) 21~ {b.R.mean():+.2f}({(b.R>0).mean():.0%}) | 그날 종가에 샀다면 이긴 {(g.Rc>0).mean():.0%} {g.Rc.median():+.2f}중앙 | 20일 뒤 오름 {(g.fw.dropna()>0).mean():.0%} {g.fw.mean()*100:+.1f}%")
