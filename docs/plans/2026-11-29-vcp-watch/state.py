# 11/25 종가 기준 VCP 관찰 상태 — 기다리는 중 / 오늘 돌파 / 그 뒤 결과
import sys, json, numpy as np, pandas as pd
S=sys.argv[1]; TH=0.03; ASOF=pd.Timestamp("2026-11-25")
D=pd.read_pickle(S+"/sp.pkl"); D=D[D.index<=ASOF]
O,H,L,C,V=(D[k] for k in ("Open","High","Low","Close","Volume"))
s50,s200=C.rolling(50).mean(),C.rolling(200).mean()
tmpl=(C>s200)&(s200>s200.shift(21))&(s50>s200)&(C>=H.rolling(252).max()*0.75)&(C>=L.rolling(252).min()*1.3)
v50=V.rolling(50).mean(); dry=V.rolling(10).mean()<v50; lo20=L.rolling(20).min().shift(1)
days=[d.date().isoformat() for d in C.index]; n=len(C); I=n-1
def detect(t):
    o,h,l,c,v=(x[t].values for x in (O,H,L,C,V)); tp,dr,va,l20=tmpl[t].values,dry[t].values,v50[t].values,lo20[t].values
    piv=[]; up=True; ext=0; exi=0; sigs=[]
    for i in range(1,n):
        if np.isnan(h[i]): continue
        if up:
            if h[i]>ext: ext,exi=h[i],i
            elif l[i]<=ext*(1-TH): piv.append(("H",exi,ext)); up=False; ext,exi=l[i],i
        else:
            if l[i]<ext: ext,exi=l[i],i
            elif h[i]>=ext*(1+TH): piv.append(("L",exi,ext)); up=True; ext,exi=h[i],i
        if i<n-260 or not(tp[i] and dr[i]): continue
        P=[p for p in piv if p[1]>=i-130]; hs=[k for k,p in enumerate(P) if p[0]=="H"]
        if not hs: continue
        k0=max(hs,key=lambda k:P[k][2]); seq=P[k0:]
        if not up: seq=seq+[("L",exi,ext)]
        if seq[-1][0]!="L": continue
        pairs=[(seq[m][2],seq[m+1][2]) for m in range(0,len(seq)-1,2) if seq[m][0]=="H" and seq[m+1][0]=="L"]
        if len(pairs)<2 or i-seq[0][1]<15: continue
        dep=[(a-b)/a for a,b in pairs]
        if dep[0]>0.40 or dep[-1]>0.10 or any(dep[m+1]>dep[m]*0.85 for m in range(len(dep)-1)): continue
        if any(a>pairs[0][0]*1.02 for a,_ in pairs[1:]): continue
        if not(pairs[-1][1]<c[i]<pairs[-1][0]): continue
        sigs.append(dict(i=i,pivot=pairs[-1][0],stop0=pairs[-1][1],dep=[round(x*100,1) for x in dep]))
    # 시그널 → 돌파·결과 (겹침 없이)
    trades=[]; busy=-1; pending=None
    for s in sigs:
        i=s["i"]
        if i<=busy: continue
        hit=None
        for j in range(i+1,min(i+6,n)):
            if l[j]<s["stop0"]: break
            if h[j]>s["pivot"]: hit=j; break
        if hit is None:
            if i>=I-4 and not (l[i+1:I+1]<s["stop0"]).any() and not (h[i+1:I+1]>s["pivot"]).any(): pending=s
            continue
        j=hit; px=max(s["pivot"],o[j]); stop=s["stop0"]*0.995
        if (px-stop)/px>0.10: continue
        st,ex_i,ex="live",None,None
        if l[j]<=stop: st,ex_i,ex="stop",j,stop
        else:
            for kk in range(j+1,n):
                if l[kk]<=stop: st,ex_i,ex="stop",kk,min(o[kk],stop); break
                if l[kk]<l20[kk]: st,ex_i,ex="exit",kk,min(o[kk],l20[kk]); break
        cur=ex if ex is not None else c[I]
        trades.append(dict(t=t,j=j,from_=days[j],state=st,days=(ex_i if ex_i is not None else I)-j,pct=round((cur/px-1)*100,1),
                           entry=round(px,2),pivot=round(s["pivot"],2),stop=round(stop,2),close=round(float(c[I]),2),
                           chg=round((c[I]/c[I-1]-1)*100,2),volx=round(v[j]/va[j-1],1) if va[j-1] else None,dep=s["dep"],
                           below=(round((1-c[I]/s["pivot"])*100,1) if c[I]<s["pivot"] else None)))
        busy=ex_i if ex_i is not None else n
    return trades,pending
today,track,wait=[],[],[]
for t in C.columns:
    tr,pd_=detect(t)
    for r in tr:
        if r["j"]==I and r["state"]=="live": today.append(r)
        elif r["j"]>=I-60 and (r["state"]=="live" or I-(r["j"]+r["days"])<=5): track.append(r)
    if pd_ and not any(r["state"]=="live" for r in tr):
        c_=float(C[t].iloc[I]); wait.append(dict(t=t,close=round(c_,2),pivot=round(pd_["pivot"],2),stop=round(pd_["stop0"]*0.995,2),
            to_pivot=round((pd_["pivot"]/c_-1)*100,1),stop_pct=round((1-pd_["stop0"]*0.995/pd_["pivot"])*100,1),dep=pd_["dep"]))
for r in today+track: r.pop("j",None)
out=dict(asof=days[I],today=today,wait=wait,track=track)
json.dump(out,open(S+"/vcp_state.json","w"),ensure_ascii=False,indent=1)
print(len(today),"돌파 ·",len(wait),"기다림 ·",len(track),"결과")
for k in ("today","wait","track"):
    for r in out[k]: print(k, {x:r.get(x) for x in ("t","pivot","stop","to_pivot","stop_pct","pct","state","days","from_","dep","volx","below")})
