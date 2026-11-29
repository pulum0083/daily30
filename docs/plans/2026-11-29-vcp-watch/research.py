# 두 탭(쿨라매기·VCP) 규칙을 2024~2026에 그대로 따랐다면 — 매매별 성적 + 계좌 시뮬레이션 vs SPY
import sys, numpy as np, pandas as pd, yfinance as yf, warnings; warnings.filterwarnings('ignore')
S=sys.argv[1]; SLIP=0.001
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
idx=C.index; lo20=L.rolling(20).min().shift(1)
# ── 쿨라매기(지금 탭, hy_bt.py와 같은 규칙) ──
r1,r3,r6=C/C.shift(21)-1,C/C.shift(63)-1,C/C.shift(126)-1
top=pd.concat([x.rank(axis=1,pct=True) for x in (r1,r3,r6)]).groupby(level=0).max()>=0.98
run=C/C.rolling(126).min()-1>=.30; s10,s20=C.rolling(10).mean(),C.rolling(20).mean()
above=(C>s10)&(C>s20)&(s10>s20)
tight=(H.rolling(10).max()-L.rolling(10).min())/C<.6*((H.rolling(20).max()-L.rolling(20).min())/C).shift(10)
hl=L.rolling(10).min()>L.rolling(20).min().shift(10); pv10=H.rolling(10).max(); near=C/pv10-1>-.08
adr=(H/L-1).rolling(20).mean()
TR=np.maximum(H-L,np.maximum((H-C.shift()).abs(),(L-C.shift()).abs())); N=TR.ewm(alpha=1/20,adjust=False).mean()
kq=top&run&above&tight&hl&near&C.notna()&(adr>=.03)
def exit_from(o,l,l20,e,stop,n):
    if l[e]<=stop: return e,stop
    for k in range(e+1,n):
        if l[k]<=stop: return k,min(o[k],stop)
        if l[k]<l20[k]: return k,min(o[k],l20[k])
    return None,None
qul=[]
for t in C.columns:
    o,h,l,c=(x[t].values for x in (O,H,L,C)); nn_,sm,l20,pv,sig=N[t].values,s10[t].values,lo20[t].values,pv10[t].values,kq[t].values
    n=len(c); i=130
    while i<n-1:
        ent=None
        if sig[i]:
            for j in range(i+1,min(i+6,n)):
                if h[j]>pv[i]: ent=(j,max(pv[i],o[j])); break
                if c[j]<sm[j]: break
        if not ent or np.isnan(nn_[ent[0]-1]): i+=1; continue
        j,px=ent; px*=1+SLIP; stop=px-2*nn_[j-1]
        k,ex=exit_from(o,l,l20,j,stop,n)
        if k is None: qul.append((t,idx[j],None,px,c[-1],True)); break   # 아직 진행 중 — 마지막 종가로 평가
        qul.append((t,idx[j],idx[k],px,ex*(1-SLIP),False)); i=k+1
# ── VCP(새 탭) ──
sys.path.insert(0,"scripts"); import vcp_watch as vw
trend,dry,_,v50=vw.frames(H,L,C,V); I=len(C)-1
vcp=[]
for t in C.columns:
    o,h,l,c,v=(x[t].to_numpy(dtype=float) for x in (O,H,L,C,V))
    trades,_=vw.scan(o,h,l,c,v,trend[t].to_numpy(),dry[t].to_numpy(),lo20[t].to_numpy(dtype=float),v50[t].to_numpy(dtype=float),I)
    for r in trades:
        px=r["entry"]*(1+SLIP)
        if r["ex_i"] is None: vcp.append((t,idx[r["j"]],None,px,c[I],True))
        else: vcp.append((t,idx[r["j"]],idx[r["ex_i"]],px,r["ex"]*(1-SLIP),False))
cols=["t","buy","sell","px","out","open"]
Q=pd.DataFrame(qul,columns=cols); Vv=pd.DataFrame(vcp,columns=cols)
for T in (Q,Vv): T["ret"]=T.out/T.px-1; T["hold"]=[(np.searchsorted(idx,s)-np.searchsorted(idx,b)) if s is not None else (I-np.searchsorted(idx,b)) for b,s in zip(T.buy,T.sell)]
spy=yf.download("SPY",start="2023-12-01",end="2026-11-26",auto_adjust=True,progress=False)["Close"].squeeze()
def yr_ret(y):
    s=spy[(spy.index.year==y)]; p=spy[spy.index<s.index[0]].iloc[-1]; return s.iloc[-1]/p-1
def trades_stats(T,y):
    x=T[T.buy.dt.year==y]; w=x.ret>0
    return dict(n=len(x),win=w.mean(),avg=x.ret.mean(),med=x.ret.median(),avg_win=x.ret[w].mean(),avg_loss=x.ret[~w].mean(),
                best=x.ret.max(),hold=x.hold.median(),open_=int(x.open.sum()))
def portfolio(T,y,slots=10,start=1.0):
    """그해 1월 첫날 현금 start, 매수 신호마다 그 시점 계좌 가치의 1/slots를 넣는다(빈 자리가 없으면 건너뜀). 연말(또는 마지막 날) 가치."""
    days=idx[idx.year==y]; x=T[T.buy.dt.year==y].sort_values(["buy","t"])
    cash=start; pos=[]; skipped=0; eq_hist=[]
    ev={}
    for r in x.itertuples(): ev.setdefault(r.buy,[]).append(r)
    closeP=C
    for d in days:
        # 팔기
        keep=[]
        for p in pos:
            if p["sell"] is not None and p["sell"]<=d: cash+=p["sh"]*p["out"]
            else: keep.append(p)
        pos=keep
        val=cash+sum(p["sh"]*closeP.at[d,p["t"]] for p in pos if not np.isnan(closeP.at[d,p["t"]]))
        for r in ev.get(d,[]):
            if len(pos)>=slots: skipped+=1; continue
            amt=min(cash,val/slots)
            if amt<=0: skipped+=1; continue
            sh=amt/r.px; cash-=amt
            pos.append(dict(t=r.t,sh=sh,sell=(r.sell if r.sell is not None and r.sell.year==y else None),out=r.out))
        eq_hist.append(cash+sum(p["sh"]*closeP.at[d,p["t"]] for p in pos if not np.isnan(closeP.at[d,p["t"]])))
    eq=pd.Series(eq_hist,index=days); mdd=(eq/eq.cummax()-1).min()
    return eq.iloc[-1]/start-1, mdd, skipped, len(x)
spy_eq=lambda y: (lambda s:(s/s.cummax()-1).min())(spy[spy.index.year==y])
print("※ 2026은 11/25까지. 체결 손해 0.1%씩 반영, 수수료·세금 없음. S&P 500 현재 구성 종목(생존 편향).")
for name,T in (("쿨라매기 탭",Q),("VCP 탭",Vv)):
    print(f"\n=== {name} ===")
    for y in (2024,2025,2026):
        s=trades_stats(T,y); pr,mdd,sk,nt=portfolio(T,y)
        print(f"{y}: 매매 {s['n']}번 · 승률 {s['win']:.0%} · 한 번 평균 {s['avg']*100:+.2f}% (중앙값 {s['med']*100:+.2f}%) · "
              f"이긴 평균 {s['avg_win']*100:+.1f}% / 진 평균 {s['avg_loss']*100:+.1f}% · 최고 {s['best']*100:+.0f}% · 보유 중앙 {s['hold']:.0f}일"
              f"{' · 진행 중 '+str(s['open_']) if s['open_'] else ''}")
        print(f"      계좌(10칸) 1년 {pr*100:+.1f}% · 최대 낙폭 {mdd*100:.1f}% · 자리 없어 못 산 매매 {sk}/{nt}  |  SPY {yr_ret(y)*100:+.1f}% (최대 낙폭 {spy_eq(y)*100:.1f}%)")
# 두 탭을 합쳐서
QV=pd.concat([Q,Vv]); print("\n=== 두 탭 합쳐서(한 계좌 10칸) ===")
for y in (2024,2025,2026):
    pr,mdd,sk,nt=portfolio(QV,y); print(f"{y}: 계좌 {pr*100:+.1f}% · 최대 낙폭 {mdd*100:.1f}% · 못 산 매매 {sk}/{nt} | SPY {yr_ret(y)*100:+.1f}%")
Q.to_pickle(S+"/res_q.pkl"); Vv.to_pickle(S+"/res_v.pkl")
