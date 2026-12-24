# 산타랠리·7,428 시안의 근거 계산 — S&P 500 쌍바닥 사례(목선 돌파 여부와 그 뒤 60거래일)

import pickle,sys,numpy as np
d=pickle.load(open(sys.argv[1]+"/gspc.pkl","rb")); D=[r[0] for r in d]; C=np.array([r[3] for r in d]);H=np.array([r[1] for r in d]);L=np.array([r[2] for r in d]);N=len(C)
for x in("2026-10-06","2026-11-20","2026-12-02","2026-12-15","2026-12-16","2026-12-03"): k=D.index(x);print(x,round(H[k],2),round(L[k],2),round(C[k],2))
k1,k2,kn=[D.index(x) for x in("2026-11-20","2026-12-15","2026-12-02")]
print("고점→바닥",C[k1]/C[D.index("2026-10-06")]-1,C[k2]/C[D.index("2026-10-06")]-1,"간격",k2-k1,"반등",H[kn]/C[k1]-1, "종가목",max(C[k1:k2]))
ma=lambda n:np.concatenate([np.full(n-1,np.nan),np.convolve(C,np.ones(n)/n,'valid')])
m50,m200,m20=ma(50),ma(200),ma(20)
# 쌍바닥: 252일 고점 대비 -8% 이하 종가 바닥 둘(±10일 최저), 간격 10~60일, 차이 3% 안, 사이 고점(장중)이 두 바닥보다 5%+, 둘째 바닥이 확정된 뒤
def pairs(dep=.08,tol=.03,reb=.05,gmin=10,gmax=60):
    out=[];w=5
    hi=[C[max(0,i-251):i+1].max() for i in range(N)]
    piv=[i for i in range(w,N-w) if C[i]==C[i-w:i+w+1].min() and C[i]<=hi[i]*(1-dep)]
    used=-1
    for a in range(len(piv)):
        for b in range(a+1,len(piv)):
            i,j=piv[a],piv[b]
            if j-i>gmax: break
            if j-i<gmin or i<=used: continue
            if abs(C[j]/C[i]-1)>tol: continue
            if C[i:j+1].min()<min(C[i],C[j]): continue
            if C[i]>C[max(0,i-60):i+1].min(): continue
            nk=H[i:j+1].max()
            if nk/max(C[i],C[j])-1<reb: continue
            br=None
            for k in range(j+1,min(N,j+61)):
                if C[k]<min(C[i],C[j]): break
                if C[k]>nk: br=k;break
            else: k=None
            fail=k if br is None else None
            out.append((i,j,nk,br,fail)); used=j; break
    return out
P=pairs(); 
r=lambda a,n: (C[a+n]/C[a]-1)*100 if a+n<N else None
print(len(P))
A=[];B=[]
for i,j,nk,br,f in P:
    if br is not None:
        # 돌파 뒤 60일 안에 50일선 아래 종가?
        f60=r(br,60); low=(C[br:br+61].min()/C[br]-1)*100
        under=next((k-br for k in range(br+1,min(N,br+61)) if C[k]<nk*0.97),None)
        A.append((f60,r(br,20),r(br,252),low,under)); print(D[i],D[j],"목",round(nk,1),"돌파",D[br],[round(x,1) if x is not None else None for x in(r(br,20),f60,r(br,252),low)],"목-3%:",under)
    else: B.append(r(j,60)); print(D[i],D[j],"목",round(nk,1),"실패",D[f] if f else "60일 못넘음", )
f=[x[0] for x in A if x[0] is not None]; print("돌파",len(A),"60일평균",np.mean(f),np.median(f),sum(v>0 for v in f),len(f)); print("실패",len(B))
for dep in(.08,.1):
  for tol in(.02,.03,.04):
    Q=pairs(dep,tol); f=[r(b,60) for *_,b,_ in Q if b is not None and r(b,60) is not None]; print(dep,tol,len(Q),len(f),round(np.mean(f),2),round(np.median(f),2),sum(v>0 for v in f))
print(m20[-1],m50[-1],m200[-1])
