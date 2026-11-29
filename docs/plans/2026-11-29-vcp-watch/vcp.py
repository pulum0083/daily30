# 그림 속 VCP(흔들림 −20→−10→−5%, 거래량 마름, 마지막 바닥 아래 손절)를 일봉 규칙으로 만들어 백테스트
import sys, numpy as np, pandas as pd
S=sys.argv[1]; SLIP=0.001; TH=0.03
D=pd.read_pickle(S+"/sp.pkl"); O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
s50,s200=C.rolling(50).mean(),C.rolling(200).mean()
tmpl=(C>s200)&(s200>s200.shift(21))&(s50>s200)&(C>=H.rolling(252).max()*0.75)&(C>=L.rolling(252).min()*1.3)
v50=V.rolling(50).mean(); dry=V.rolling(10).mean()<v50
lo20=L.rolling(20).min().shift(1)

def run(t, mode):
    o,h,l,c,v=(x[t].values for x in (O,H,L,C,V)); tp,dr,va,l20=tmpl[t].values,dry[t].values,v50[t].values,lo20[t].values
    n=len(c); piv=[]; up=True; ext=h[0] if not np.isnan(h[0]) else 0; exi=0; out=[]; busy=-1
    for i in range(1,n-1):
        if np.isnan(h[i]): continue
        if up:
            if h[i]>ext: ext,exi=h[i],i
            elif l[i]<=ext*(1-TH): piv.append(("H",exi,ext)); up=False; ext,exi=l[i],i
        else:
            if l[i]<ext: ext,exi=l[i],i
            elif h[i]>=ext*(1+TH): piv.append(("L",exi,ext)); up=True; ext,exi=h[i],i
        if i<=busy or i<260 or not (tp[i] and dr[i]): continue
        P=[p for p in piv if p[1]>=i-130]
        hs=[k for k,p in enumerate(P) if p[0]=="H"]
        if not hs: continue
        k0=max(hs,key=lambda k:P[k][2]); seq=P[k0:]
        if not up: seq=seq+[("L",exi,ext)]          # 진행 중인 흔들림
        if seq[-1][0]!="L": continue                 # 지금은 마지막 흔들림 안이어야 한다
        pairs=[(seq[m][2],seq[m+1][2]) for m in range(0,len(seq)-1,2) if seq[m][0]=="H" and seq[m+1][0]=="L"]
        if len(pairs)<2 or i-seq[0][1]<15: continue
        dep=[(a-b)/a for a,b in pairs]
        if dep[0]>0.40 or dep[-1]>0.10 or any(dep[m+1]>dep[m]*0.85 for m in range(len(dep)-1)): continue
        if any(a>pairs[0][0]*1.02 for a,_ in pairs[1:]): continue
        pivot,stop0=pairs[-1][0],pairs[-1][1]
        if not (stop0<c[i]<pivot): continue
        # 돌파 찾기(5거래일)
        for j in range(i+1,min(i+6,n)):
            if l[j]<stop0: break
            if h[j]>pivot:
                volx=v[j]/va[j-1] if va[j-1] else np.nan
                if mode=="pivot": px=max(pivot,o[j]); e=j
                else:
                    if not volx>=1.5 or j+1>=n: break
                    e=j+1; px=o[e]
                px*=1+SLIP; stop=stop0*0.995
                if (px-stop)/px>0.10 or px<=stop: break
                R=None
                if l[e]<=stop: R=-1; ex_i=e
                else:
                    for kk in range(e+1,n):
                        if l[kk]<=stop: ex=min(o[kk],stop); break
                        if l[kk]<l20[kk]: ex=min(o[kk],l20[kk]); break
                    else: break
                    ex*=1-SLIP; R=(ex-px)/(px-stop); ex_i=kk
                out.append(dict(t=t,d=C.index[e],R=R,ret=R*(px-stop)/px,stoppct=(px-stop)/px,volx=volx,hold=ex_i-e))
                busy=ex_i; break
    return out
def rep(name,T):
    x=T[T.d.dt.year!=2025]
    return (f"{name:30s} {len(T):5d}건 평균 {T.R.mean():+.2f}R (2025제외 {x.R.mean():+.2f}R) 승률 {(T.R>0).mean():.0%} "
            f"한 번 수익 평균 {T.ret.mean()*100:+.2f}% (2025제외 {x.ret.mean()*100:+.2f}%) 손절폭 중앙 {T.stoppct.median()*100:.1f}% 보유 중앙 {T.hold.median():.0f}일")
for mode in ("pivot","nextopen"):
    T=pd.DataFrame([r for t in C.columns for r in run(t,mode)]); T=T[T.d>="2016-01-01"]
    print(rep("VCP · "+("피벗 돌파 때 삼" if mode=="pivot" else "거래량 1.5배 확인 → 다음 날 시가"),T))
    if mode=="pivot":
        print(rep("   └ 그중 돌파일 거래량 1.5배↑",T[T.volx>=1.5])); print(rep("   └ 그중 1.5배 미만",T[T.volx<1.5]))
        for a,b in [("2016","2020"),("2021","2026")]:
            print(rep(f"   {a}~{b}",T[(T.d>=a)&(T.d<=b+"-12-31")]))
    T.to_pickle(S+f"/vcp_{mode}.pkl")
