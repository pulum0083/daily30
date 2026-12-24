# 산타랠리·7,428 시안의 근거 계산 — 산타 구간 76번과 그 뒤 3월 말까지, 과거 경로 분포

import sys,json,io,contextlib
S=sys.argv[1]; sys.argv=[ "x",S]
with contextlib.redirect_stdout(io.StringIO()):
    exec(open(S+"/db.py").read()); 
g=globals()
base=D.index("2026-12-23")
rows=[]
ys=sorted({x[:4] for x in D})
for y in ys[:-1]:
    b=[k for k in range(N) if D[k][:4]==str(int(y)+1)]
    a=[k for k in range(N) if D[k][:4]==y]
    if len(a)<200 or len(b)<2: continue
    s=a[-1]-5; f=b[1]; q=[k for k in b if D[k][5:7]<="03"][-1]
    rows.append(dict(y=int(y)+1,s=s,f=f,q=q,santa=(C[f]/C[s]-1)*100,after=(C[q]/C[f]-1)*100,mx=(C[s+1:f+1].max()/C[s]-1)*100,path=[(C[s+k]/C[s]-1)*100 if s+k<N else None for k in range(66)]))
need=(7427.36/C[base]-1)*100
print("need",need,"평균도착",C[base]*(1+np.mean([r['santa'] for r in rows])/100))
print("기간중",sum(r['mx']>=need for r in rows),"끝값",sum(r['santa']>=need for r in rows),"최근10 기간중",sum(r['mx']>=need for r in rows[-10:]),"끝",sum(r['santa']>=need for r in rows[-10:]))
x=[r['santa'] for r in rows];yy=[r['after'] for r in rows]; print("상관",np.corrcoef(x,yy)[0,1])
for nm,R in(("+",[r for r in rows if r['santa']>0]),("-",[r for r in rows if r['santa']<=0])): a=[r['after'] for r in R]; print(nm,len(R),round(np.mean(a),2),round(np.median(a),2),sum(v>0 for v in a), "3월말까지 -5% 이하",sum(v<=-5 for v in a))
print("streak3 miss: 과거 연속", [r['y'] for r in rows if r['santa']<=0])
# 돌파 뒤 이평 아래
brs=[(i,j,nk,b) for i,j,nk,b,f in P if b is not None]
for nm,m in(("50",m50),("200",m200),("20",m20)):
    o=[]
    for i,j,nk,b in brs:
        u=next((k for k in range(b+1,min(N,b+61)) if C[k]<m[k]),None); o.append((D[b],D[u] if u else None,round((C[b+60]/C[b]-1)*100,1),round((C[u+60]/C[u]-1)*100,1) if u else None, C[b]>m[b]))
    print(nm,o)
# 목선 1% 안 접근 뒤 결과
near=[]
for i,j,nk,b,f in P[:-1]:
    end=b or f or j+60
    a=next((k for k in range(j+1,end+1) if C[k]>=nk*(7378.44/7427.36)),None)
    if a and a!=b: near.append((D[a],"돌파" if b else ("바닥이탈" if f and C[f]<min(C[i],C[j]) else "못넘음")))
    elif a: near.append((D[a],"바로돌파"))
print(len(P)-1,"접근",len(near),near)
print("돌파",len(brs),"바닥이탈",sum(1 for i,j,nk,b,f in P[:-1] if b is None and f and C[f]<min(C[i],C[j])), "못넘음",sum(1 for i,j,nk,b,f in P[:-1] if b is None and not(f and C[f]<min(C[i],C[j]))))
r60=(C[60:]/C[:-60]-1)*100
q=np.array([r['path'] for r in rows],float); 
fan={p:[round(float(v),3) for v in np.nanpercentile(q,p,axis=0)] for p in(10,25,50,75,90)}
print("fan 65일",{p:fan[p][-1] for p in fan},"최종 7428위",sum(q[:,65]>=need))
st=D.index("2026-09-30")
json.dump(dict(hist=[[D[k],round(float(C[k]),2),round(float(m50[k]),2),round(float(m200[k]),2)] for k in range(st,N)],rows=[[r['y'],round(float(r['santa']),5),round(float(r['after']),5)] for r in rows],fan=fan,need=need,
  brk=[[D[i],D[j],D[b],round(float((C[b+60]/C[b]-1)*100),1)] for i,j,nk,b in brs]),open(S+"/m.json","w"))
# 세 갈래의 과거 평균 경로 — 셋 다 58거래일(올해 1/5 → 3/31). 1은 목선을 넘은 날부터, 2·3은 산타 구간 끝부터. 3은 구간 안 평균도 쓴다
W=58
def pth(st,n): return np.array([[(C[k+j]/C[k]-1)*100 for j in range(n+1)] for k in st])
pos=[r for r in rows if r['santa']>0]; neg=[r for r in rows if r['santa']<=0]
G={"1":pth([b for *_,b in brs],W),"2":pth([r['f'] for r in pos],W),"3":pth([r['f'] for r in neg],W)}
for k,a in G.items(): print(k,a.shape,"끝 평균",round(a[:,-1].mean(),2),"오른 수",int((a[:,-1]>0).sum()))
w3=pth([r['s'] for r in neg],7).mean(0)
rr=(C[W:]/C[:-W]-1)*100; print("아무 58거래일",round(rr.mean(),2),round((rr>0).mean()*100,1))
aft=[(C[r['f']+W]/C[r['f']]-1)*100 for r in rows]; print("상관",round(np.corrcoef([r['santa'] for r in rows],aft)[0,1],3))
u=[next((k for k in range(b+1,b+W+1) if C[k]<m50[k]),None) for *_,b in brs]; u=[k for k in u if k]; print("50일선 아래",len(u),"그 뒤 58일 상승",sum(C[k+W]>C[k] for k in u))
for dep in(.08,.1):
  for tol in(.02,.03,.04):
    f=[(C[b+W]/C[b]-1)*100 for *_,b,_ in pairs(dep,tol) if b is not None]; print("기준",dep,tol,len(f),round(np.mean(f),2),sum(v>0 for v in f))
mm=json.load(open(S+"/m.json"))
mm["g"]={k:dict(avg=[float(x) for x in a.mean(0)],q25=[float(x) for x in np.percentile(a,25,axis=0)],q75=[float(x) for x in np.percentile(a,75,axis=0)],n=len(a),up=int((a[:,-1]>0).sum())) for k,a in G.items()}
mm["w3"]=[float(x) for x in w3]; mm["rows"]=[[r['y'],float(r['santa']),float(v)] for r,v in zip(rows,aft)]
mm["brk"]=[[D[i],D[j],D[b],round(float((C[b+W]/C[b]-1)*100),1)] for i,j,nk,b in brs]
json.dump(mm,open(S+"/m.json","w"))
