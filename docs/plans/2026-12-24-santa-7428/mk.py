# 산타랠리·7,428 시안 HTML을 만드는 스크립트

import json,sys,re,datetime as dt
S=sys.argv[1]; m=json.load(open(S+"/m.json")); V=json.load(open("web/data/views-home.json"))
H=m["hist"]; now=H[-1][1]; LV=7428; need=(LV/now-1)*100
css=re.search(r"<style>(.*?)</style>",open("docs/prototypes/2026-12-22-wallst-2027.html").read(),re.S).group(1)
hol={"2026-12-25","2027-01-01","2027-01-18","2027-02-15","2027-03-26"}
fut=[];d=dt.date(2026,12,23)
while True:
    d+=dt.timedelta(1)
    if d>dt.date(2027,3,31):break
    if d.weekday()<5 and d.isoformat() not in hol: fut.append(d.isoformat())
nh=len(H);nf=len(fut);T=nh-1+nf;print("미래 거래일",nf)
lo,hi=6700,8050
X=lambda i:round(i/T*100,2);Y=lambda v:round((hi-v)/(hi-lo)*100,2)
# 세 갈래 선 — 과거 평균 경로. 산타 구간(7거래일) 끝 = 1/5에서 출발해 3/31까지 58거래일. 카드 숫자와 같은 값이다
G=m["g"]; mid=(now+LV)/2; f1=lambda v:("+" if v>0 else "−" if v<0 else "")+f"{abs(v):.1f}%"
ST={"1":LV,"2":mid,"3":now*(1+m["w3"][-1]/100)}
def val(k,j,q="avg"):   # j = 12/23 뒤 거래일
    if j<=7: return now*(1+m["w3"][j]/100) if k=="3" else now+(ST[k]-now)*j/7
    return ST[k]*(1+G[k][q][j-7]/100)
SC=[("1","계속 상승"),("2","박스권"),("3","다시 하락")]
END={k:val(k,nf) for k,_ in SC}; AV={k:f1(G[k]["avg"][-1]) for k,_ in SC}; print(END,AV)
line="M"+" L".join(f"{X(i)},{Y(h[1])}" for i,h in enumerate(H))
KS=[0,7,*range(12,nf,5),nf]   # 선은 5거래일마다 한 점, 툴팁은 매일
fl=lambda k:"M"+" L".join(f"{X(nh-1+j)},{Y(val(k,j))}" for j in KS)
bn=lambda k:"M"+" L".join(f"{X(nh-1+j)},{Y(val(k,j,'q75'))}" for j in KS[1:])+" L"+" L".join(f"{X(nh-1+j)},{Y(val(k,j,'q25'))}" for j in KS[:0:-1])+" Z"
ly=[];
for k,_ in SC: ly.append(max(Y(END[k]),ly[-1]+12.5 if ly else 0))
ix={h[0]:i for i,h in enumerate(H)}
all_d=[h[0] for h in H]+fut
mon=[(i,all_d[i]) for i in range(1,len(all_d)) if all_d[i][:7]!=all_d[i-1][:7]]
s0,s1=X(nh),X(nh+6)
g="".join(f'<i class="yg" style="top:{Y(v)}%"><s>{v:,}</s></i>' for v in(7000,7500,8000))
f0=lambda v:("+" if v>0 else "−")+f"{abs(v):.1f}%"
main=f'''<div class="yr fan"><div class="mc" id="mc">{g}
<i class="sw" style="left:{s0}%;width:{round(s1-s0,2)}%"></i>
<svg viewBox="0 0 100 100" preserveAspectRatio="none">{"".join(f'<path class="bd c{k}" d="{bn(k)}"/>' for k,_ in SC)}{"".join(f'<path class="fl c{k}" d="{fl(k)}"/>' for k,_ in SC)}<path class="lv" d="M0,{Y(LV)} L100,{Y(LV)}"/><path class="px" d="{line}"/></svg>
<span class="ml lv" style="left:1%;top:{Y(LV)}%">7,428</span>
<i class="pt" style="left:{X(ix['2026-11-20'])}%;top:{Y(6910.39)}%"></i><i class="pt" style="left:{X(ix['2026-12-15'])}%;top:{Y(6893.46)}%"></i>
<span class="ml bt" style="left:{(X(ix['2026-11-20'])+X(ix['2026-12-15']))/2}%;top:{Y(6860)}%">쌍바닥 11/20 · 12/15</span>
<i class="pt o" style="left:{X(ix['2026-12-02'])}%;top:{Y(7427.36)}%"></i>
<i class="pt n" style="left:{X(nh-1)}%;top:{Y(now)}%"></i>
<span class="ml sn" style="left:{(s0+s1)/2}%;top:3%">산타 구간<br>12/24~1/5</span>
{"".join(f'<i class="pt c{k}" style="left:100%;top:{Y(END[k])}%"></i><button class="ml en c{k}" data-s="{k}" style="top:{ly[i]:.2f}%"><span><u>{k}</u>{t}</span><b>{END[k]:,.0f}</b></button>' for i,(k,t) in enumerate(SC))}
<i class="cxl" id="cxl"></i></div><div class="mo">{"".join(f'<em style="left:{X(i)}%">{int(x[5:7])}월</em>' for i,x in mon)}</div></div>'''
# 문턱 사다리
a,b=7365,7440; lx=lambda v:round((v-a)/(b-a)*100,2)
m50,m200=H[-1][2],H[-1][3]
ladder="".join(f'<i class="{c}" style="left:{lx(v)}%"></i><span class="{c} {p}" style="left:{lx(v)}%"><b>{v:,.0f}</b>{t}</span>' for v,t,c,p in((now,"지금","n","dnw"),(m200,"200일선","g","upw"),(m50,"50일선","g","dnw"),(LV,"목선","o","upw")))
# 산점도
R=m["rows"];xa,xb,ya,yb=-4.6,8,-22,18
print(max(r[1] for r in R),min(r[1] for r in R),max(r[2] for r in R),min(r[2] for r in R))
sx=lambda v:round((v-xa)/(xb-xa)*100,2);sy=lambda v:round((yb-v)/(yb-ya)*100,2)
f1=lambda v:("+" if v>0 else "−" if v<0 else "")+f"{abs(v):.1f}%"
dots="".join(f'<i class="{"u" if r[2]>0 else "d"}{" l3" if r[0]>=2024 else ""}" tabindex="0" style="left:{sx(r[1])}%;top:{sy(r[2])}%" data-t="{r[0]-1}~{r[0]}년|산타 구간 {f1(r[1])}|그 뒤 석 달 {f1(r[2])}"></i>' for r in R)
lab="".join(f'<span class="sl" style="left:{sx(r[1])}%;top:{sy(r[2])}%">{r[0]}</span>' for r in R if r[0] in(2020,2019,2008,1991,2024))
pos=[r for r in R if r[1]>0];neg=[r for r in R if r[1]<=0]
av=lambda q:sum(r[2] for r in q)/len(q);up=lambda q:sum(r[2]>0 for r in q)
print(len(pos),av(pos),up(pos),len(neg),av(neg),up(neg))
B=m["brk"];mxb=18
bars="".join(f'<div class="br2"><span>{x[2][:4]}.{int(x[2][5:7])}</span><div><i class="{"u" if x[3]>0 else "d"}" style="{"left:45%" if x[3]>0 else f"right:55%"};width:{abs(x[3])/mxb*(53 if x[3]>0 else 43):.1f}%"></i></div><b class="{"up" if x[3]>0 else "dn"}">{f1(x[3])}</b></div>' for x in B)
print("돌파 평균",sum(x[3] for x in B)/11)
# 홈 스파크
w=H; l2,h2=min(x[1] for x in w),max(x[1] for x in w);sX=lambda i:round(i/(len(w)-1)*104,1);sY=lambda v:round(3+(h2-v)/(h2-l2)*28,1)
sp="M"+" L".join(f"{sX(i)},{sY(x[1])}" for i,x in enumerate(w))
sv=f'<svg viewBox="0 0 104 34" class="hsp"><path d="{sp} L104,34 L0,34Z" class="ar"/><line x1="0" x2="104" y1="{sY(LV)}" y2="{sY(LV)}"/><path d="{sp}" class="ln2"/><circle cx="104" cy="{sY(now)}" r="3.4"/></svg><em style="top:{sY(LV)-15}px">7,428</em>'
st=V["rows"][0];ak=V["rows"][1]
js=json.dumps(dict(d=all_d,c=[h[1] for h in H],q=[[round(val(k,j)) for k,_ in SC] for j in range(nf+1)],n=nh),separators=(",",":"))
html=f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>시안 · 산타랠리와 7,428</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/variable/pretendardvariable.css">
<style>{css}
:root{{--or:#D9680B}}
.hr{{display:grid;grid-template-columns:1fr 104px 14px;gap:12px;align-items:center;padding:12px 16px;border-top:1px solid var(--hair);color:inherit;text-decoration:none}}
.hr .k{{display:flex;justify-content:space-between;gap:8px;font-size:12px;font-weight:700;color:var(--muted)}}.hr .k em{{font-weight:500;white-space:nowrap}}
.hr .big{{font-size:15.5px;font-weight:800;line-height:1.35;margin-top:3px}}.hr .ds{{font-size:12px;color:#334155;margin-top:2px;line-height:1.45}}.hr .nowv{{font-size:16px;font-weight:800;color:var(--ink);letter-spacing:-.2px}}.hr .go{{color:#94A3B8;font-weight:700}}.hr.old{{opacity:.5}}
.hg{{position:relative;height:34px}}.hsp{{width:104px;height:34px;overflow:visible;display:block}}.hsp .ln2{{fill:none;stroke:#334155;stroke-width:1.4;stroke-linejoin:round}}.hsp .ar{{fill:#0F172A;opacity:.06}}.hsp line{{stroke:var(--or);stroke-dasharray:3 2}}.hsp circle{{fill:#13151A;stroke:#fff;stroke-width:1.5}}.hg em{{position:absolute;right:0;font-size:10.5px;font-weight:800;color:var(--or)}}
.page h2{{margin-top:34px}}.big3{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:14px 0 0}}.big3 div{{background:var(--soft);border-radius:10px;padding:11px 12px}}.big3 span,.big3 em{{display:block;font-size:12px;color:var(--muted);line-height:1.4}}.big3 b{{display:block;font-size:20px;font-weight:800;margin:1px 0}}
.mc{{position:relative;height:300px;cursor:crosshair;touch-action:pan-y}}.mc svg{{position:absolute;inset:0;width:100%;height:100%}}.mc path{{fill:none;vector-effect:non-scaling-stroke;stroke-linejoin:round}}
.mc .px{{stroke:#13151A;stroke-width:2}}.mc .lv{{stroke:var(--or);stroke-width:1.6;stroke-dasharray:5 4}}
.sw{{position:absolute;top:0;bottom:0;background:#2F9E6E;opacity:.15}}
.ml{{position:absolute;font-size:12px;font-weight:700;line-height:1.35;white-space:nowrap;pointer-events:none}}.ml.lv{{color:var(--or);transform:translateY(3px)}}.ml.bt{{transform:translate(-50%,2px);color:#1D4FA3}}.ml.sn{{transform:translateX(-50%);color:#1E7350;text-align:center}}.ml.en{{left:100%;margin-left:10px;transform:translateY(-50%);line-height:1.2;border:0;background:none;padding:0;font-family:inherit;text-align:left;cursor:pointer;pointer-events:auto}}.ml.en span{{display:flex;align-items:center;gap:4px;font-size:12px}}.ml.en u{{text-decoration:none;width:15px;height:15px;border-radius:50%;background:var(--c);color:#fff;font-size:11px;display:inline-flex;align-items:center;justify-content:center}}.ml.en b{{display:block;font-size:15px;font-weight:800}}.yr.fan{{margin-right:92px}}
.c1{{--c:#E03131}}.c2{{--c:#475569}}.c3{{--c:#2775ED}}.mc .fl{{stroke:var(--c);stroke-width:2.6;stroke-dasharray:7 4;transition:opacity .15s}}.mc .bd{{fill:var(--c);opacity:0;transition:opacity .15s}}.ml.en{{color:var(--c)}}
.mc[data-on="1"] :is(.fl,.en,.pt):is(.c2,.c3),.mc[data-on="2"] :is(.fl,.en,.pt):is(.c1,.c3),.mc[data-on="3"] :is(.fl,.en,.pt):is(.c1,.c2){{opacity:.18}}.mc[data-on="1"] .bd.c1,.mc[data-on="2"] .bd.c2,.mc[data-on="3"] .bd.c3{{opacity:.14}}
.pt{{position:absolute;width:10px;height:10px;border-radius:50%;transform:translate(-50%,-50%);border:2px solid #fff;background:#2775ED}}.pt.o{{background:var(--or)}}.pt:is(.c1,.c2,.c3){{background:var(--c)}}.pt.n{{background:#13151A;width:12px;height:12px}}
.cxl{{position:absolute;top:0;bottom:0;border-left:1px solid #64748B;opacity:0}}
.mo em{{font-size:12px}}.yg s,.yr .yg s{{font-size:12px}}
.lgd .o2{{width:16px;border-top:2px dashed var(--or)}}.lgd .f2{{width:14px;height:10px;background:#94A3B8;opacity:.35;border-radius:2px}}.lgd .m2{{width:16px;border-top:2.4px dashed #475569}}.lgd .m2.u{{border-color:#E03131}}.lgd .m2.d{{border-color:#2775ED}}.lgd .s2{{width:12px;height:12px;background:#2F9E6E;opacity:.25;border-radius:2px}}
.lad{{position:relative;height:104px;margin:2px 26px 0 14px}}.lad:before{{content:"";position:absolute;left:0;right:0;top:50px;height:4px;background:var(--inset);border-radius:2px}}.lad i{{position:absolute;top:52px;width:13px;height:13px;border-radius:50%;border:2px solid #fff;transform:translate(-50%,-50%);background:#94A3B8}}.lad i.n{{background:#13151A}}.lad i.o{{background:var(--or)}}
.lad span{{position:absolute;transform:translateX(-50%);font-size:12px;color:var(--muted);text-align:center;line-height:1.35;white-space:nowrap}}.lad span b{{display:block;font-size:15px;color:var(--ink)}}.lad .upw{{top:4px}}.lad .dnw{{top:63px}}.lad span.o b{{color:var(--or)}}
.sc{{cursor:pointer;transition:border-color .15s,box-shadow .15s;border:1px solid var(--hair);border-radius:12px;padding:15px 16px;margin:10px 0}}.sc h3{{display:flex;align-items:center;gap:8px;margin:0 0 9px;font-size:16.5px;font-weight:800}}.sc h3 i{{width:22px;height:22px;border-radius:50%;color:#fff;font-size:12.5px;display:inline-flex;align-items:center;justify-content:center}}.sc .st{{margin-left:auto;font-size:12px;font-weight:700;color:var(--muted);border:1px solid var(--hair);border-radius:999px;padding:3px 10px;white-space:nowrap}}
.sc h3 i{{background:var(--c)}}.sc h3 em{{width:26px;border-top:2.6px dashed var(--c)}}.sc.on{{border-color:var(--c);box-shadow:0 0 0 1px var(--c)}}.sc dd .e{{color:var(--c);font-weight:800;font-size:15px}}.sc dl{{display:grid;grid-template-columns:52px 1fr;gap:6px 10px;margin:0;font-size:13.5px;line-height:1.6}}.sc dt{{color:var(--muted);font-size:12.5px;padding-top:1px}}.sc dd{{margin:0;color:#334155}}.sc dd b{{color:var(--ink)}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0 0}}.two div{{background:var(--soft);border-radius:10px;padding:12px 14px;font-size:13px;color:#334155;line-height:1.55}}.two span{{font-size:12.5px;color:var(--muted)}}.two b.v{{display:block;font-size:20px;color:var(--ink)}}
.sp{{position:relative;height:290px;margin:0 0 0 38px;border-left:1px solid var(--hair);border-bottom:1px solid var(--hair)}}.sp>i{{position:absolute;width:10px;height:10px;border-radius:50%;transform:translate(-50%,-50%);opacity:.78;outline:none}}.sp>i.u{{background:#E86464}}.sp>i.d{{background:#5D97F1}}.sp>i.l3{{opacity:1;width:13px;height:13px;border:2px solid #13151A}}.sp>i:hover,.sp>i:focus{{opacity:1;box-shadow:0 0 0 3px rgba(19,21,26,.18)}}
.zx{{position:absolute;top:0;bottom:0;border-left:1.5px solid #94A3B8}}.zy{{position:absolute;left:0;right:0;border-top:1.5px solid #94A3B8}}.sl{{position:absolute;font-size:12px;font-weight:600;color:#475569;transform:translate(9px,-50%);pointer-events:none}}.sya{{position:absolute;right:100%;margin-right:6px;font-size:12px;color:#64748B;transform:translateY(-50%);white-space:nowrap}}.sxa{{position:absolute;top:100%;font-size:12px;color:#64748B;transform:translateX(-50%);padding-top:5px;white-space:nowrap}}.crn{{position:absolute;font-size:12px;font-weight:700;color:#64748B;padding:4px 7px;bottom:0}}
.br2{{display:grid;grid-template-columns:62px 1fr 58px;gap:8px;align-items:center;height:26px;font-size:12.5px;color:#475569;font-variant-numeric:tabular-nums}}.br2 div{{position:relative;height:14px}}.br2 div:before{{content:"";position:absolute;left:45%;top:-6px;bottom:-6px;border-left:1px solid #CBD5E1}}.br2 i{{position:absolute;top:0;bottom:0}}.br2 i.u{{background:#E86464;border-radius:0 4px 4px 0}}.br2 i.d{{background:#5D97F1;border-radius:4px 0 0 4px}}.br2 b{{text-align:right;font-weight:800}}
.cal{{display:grid;grid-template-columns:118px 1fr;font-size:13.5px;line-height:1.5}}.cal>*{{padding:8px 0;border-top:1px solid var(--hair)}}.cal b{{font-size:13px}}
.exm{{display:grid;gap:8px}}.exm div{{border:1px dashed #CBD5E1;border-radius:10px;padding:10px 14px;font-size:13px;line-height:1.6;color:#334155}}.exm b{{color:var(--ink)}}
details,.legend,.lgd,.warn{{font-size:12.5px}}.warn{{font-size:13px;padding-left:30px;margin:0}}
@media(max-width:560px){{.hr{{grid-template-columns:1fr 84px 12px;gap:10px}}.hr .k{{display:block}}.hr .k em{{display:block}}.hsp{{width:84px}}.big3 b{{font-size:16px}}.big3 div{{padding:9px}}.mc{{height:270px}}.yr.fan{{margin-right:76px}}.ml.en{{margin-left:8px}}.ml.en span{{gap:3px;letter-spacing:-.04em}}.cal{{grid-template-columns:98px 1fr}}.two div{{padding:10px 11px}}.sc{{padding:14px 13px}}.sp{{height:260px}}h1{{font-size:22px}}.mo em{{font-size:12px}}}}
</style></head><body><div class="wrap">
<span class="lab">① 종목 홈: 이름을 ‘시장 전망’으로 바꾸고 맨 위에 새 줄</span>
<section class="card"><div class="bh"><span class="t">🧭 시장 전망</span><span class="q-help">?</span></div>
<p class="bsub">앞으로의 시장을 두고 나온 말들을, 매일 실제 지수와 나란히 놓고 점검해요.</p>
<a class="hr" href="#page"><div><div class="k">산타랠리와 7,428 · 1분기 S&amp;P 500<em>12/23(수) 종가</em></div><div class="big">산타는 1분기를 모른다, 볼 선은 7,428</div><div class="ds">지금은 <b class="nowv">7,378</b> · 7,428까지 {need:.1f}% 남음 · 산타 구간 오늘 밤 시작</div></div><div class="hg">{sv}</div><span class="go">›</span></a>
<div class="hr old"><div><div class="k">{st["k"].replace("&","&amp;")}<em>12/23(수) 종가</em></div><div class="big">{st["title"]}</div><div class="ds">(지금 있는 줄 그대로)</div></div><span></span><span class="go">›</span></div>
<div class="hr old"><div><div class="k">빌 애크먼 · 12/16(수) X<em>12/23(수) 종가</em></div><div class="big">“{ak["quote"]}”</div><div class="ds">(지금 있는 줄 그대로)</div></div><span></span><span class="go">›</span></div></section>

<span class="lab" id="page">② 새 글: /views/santa-7428/ (가칭)</span>
<div class="page"><div class="crumb">종목 홈 › 시장 전망 › 산타랠리와 7,428</div>
<p class="eye">2027년 1분기 S&amp;P 500 · 매일 아침 미국장 종가로 갱신 · 지금은 12/23(수) 종가</p>
<h1>산타는 1분기를 모른다<br>볼 선은 7,428이다</h1>
<p class="lead">연말 연초 7거래일, 이른바 산타랠리에 S&amp;P 500이 7,428을 넘느냐로 1분기를 내다보는 세 갈래 시나리오가 있어요. 1950년부터 기록을 꺼내 하나씩 맞춰 봤더니, 산타가 왔는지보다 <b>그 선을 넘는지</b>가 볼 만했어요.</p>
<div class="big3"><div><span>지금 S&amp;P 500</span><b>7,378</b><em>12/23 <span class="up" style="display:inline">+0.8%</span></em></div><div><span>7,428까지</span><b>+{need:.2f}%</b><em>50포인트 남음</em></div><div><span>산타 구간</span><b>0 / 7일</b><em>오늘 밤 시작</em></div></div>

<h2>세 갈래, 과거엔 정말 그랬나</h2>
<p class="sub2">점선 세 개가 아래 시나리오 1·2·3이에요. 같은 조건이었던 해들이 그 뒤 석 달 <b>평균적으로 걸어간 길</b>을 지금 지수에 옮겨 그렸어요. 카드를 누르면 그 선만 또렷해지고, 그런 해의 절반이 들어간 범위가 보여요.</p>
<div class="lgd"><span><i class="l1"></i>S&amp;P 500 종가</span><span><i class="o2"></i>7,428</span><span><i class="s2"></i>산타 구간</span><span><i class="m2"></i>시나리오별 과거 평균</span></div>
{main}
<div class="sc c1" data-s="1" tabindex="0" style="margin-top:16px"><h3><i>1</i>계속 상승<em></em><span class="st">아직 · {need:.2f}% 남음</span></h3><dl><dt>조건</dt><dd>종가가 <b>7,428을 넘으면</b></dd><dt>그래프</dt><dd>7,428에서 출발해 3월 말 <span class="e">{END["1"]:,.0f}</span> (평균 {AV["1"]})</dd><dt>과거엔</dt><dd>비슷한 쌍바닥 31번 중 선을 넘은 건 11번이었어요. 넘은 뒤 석 달은 <b>11번 중 {G["1"]["up"]}번 올랐어요.</b> 아무 날이나 고르면 석 달 평균 +2.1%예요.</dd></dl></div>
<div class="sc c2" data-s="2" tabindex="0"><h3><i>2</i>박스권<em></em><span class="st">1/5 종가로 판정</span></h3><dl><dt>조건</dt><dd>산타 구간은 플러스인데 <b>7,428은 못 넘으면</b></dd><dt>그래프</dt><dd>지금과 7,428의 중간에서 출발해 3월 말 <span class="e">{END["2"]:,.0f}</span> (평균 {AV["2"]})</dd><dt>과거엔</dt><dd>산타가 온 해가 58번이고, 그 뒤 석 달은 <b>58번 중 {G["2"]["up"]}번 올랐어요.</b> 아무 날이나 고른 것보다 나을 게 없었어요.</dd></dl></div>
<div class="sc c3" data-s="3" tabindex="0"><h3><i>3</i>다시 하락<em></em><span class="st">1/5 종가부터 판정</span></h3><dl><dt>조건</dt><dd>산타 구간이 <b>마이너스</b>이거나, 7,428을 넘었다가 <b>50일 평균 아래로</b> 내려오면</dd><dt>그래프</dt><dd>산타 구간에 {ST["3"]:,.0f}까지 밀렸다가 3월 말 <span class="e">{END["3"]:,.0f}</span> (평균 {AV["3"]})</dd><dt>과거엔</dt><dd>산타가 안 온 해가 18번이고, 그 뒤 석 달은 <b>18번 중 {G["3"]["up"]}번 올랐어요.</b> 이름과 달리 계속 빠지지는 않았어요. 선을 넘었다가 50일 평균 아래로 내려온 9번도 그 뒤 7번은 올랐어요.</dd></dl></div>
<p class="nt">평균 %는 모두 1/5부터 3/31까지 58거래일 기준이에요. 예측이 아니라 과거 평균이고, 해마다 차이가 훨씬 컸어요. 새 종가가 나올 때마다 검은 선이 하루씩 이어져요.</p>

<h2>왜 하필 7,428일까</h2>
<p class="sub2">S&amp;P 500은 10/6 고점 7,819에서 12% 빠지며 11월 20일과 12월 중순, 거의 같은 높이에서 두 번 바닥을 찍었어요(장중 6,883 · 6,886). 그 사이 가장 높았던 곳이 12월 2일 장중 7,427.36이에요. 이 선을 넘어야 ‘쌍바닥’이 완성됐다고 봐요. 마침 50일·200일 평균도 바로 밑에 모여 있어요.</p>
<div class="lad">{ladder}</div>

<h2>산타가 온 해와 안 온 해</h2>
<p class="sub2">점 하나가 한 해예요. 오른쪽일수록 산타랠리가 컸고, 위쪽일수록 그 뒤 석 달 많이 올랐어요. 산타가 1분기를 알려 준다면 점들이 오른쪽 위로 줄을 서야 하는데, <b>그냥 흩어져 있어요.</b></p>
<div class="lgd"><span><i class="a"></i>그 뒤 상승</span><span><i class="a" style="background:#5D97F1"></i>그 뒤 하락</span><span><i class="a" style="background:#fff;border:2px solid #13151A"></i>최근 3년(모두 산타 없음)</span></div>
<div class="sp"><i class="zx" style="left:{sx(0)}%;width:0;height:auto;border-radius:0;transform:none;opacity:1"></i><i class="zy" style="top:{sy(0)}%;width:auto;height:0;border-radius:0;transform:none;opacity:1"></i>
<span class="crn" style="left:0">← 산타 없음</span><span class="crn" style="right:0">산타 옴 →</span>{dots}{lab}
{"".join(f'<span class="sya" style="top:{sy(v)}%">{("+" if v>0 else "−" if v<0 else "")}{abs(v)}%</span>' for v in(10,0,-10,-20))}{"".join(f'<span class="sxa" style="left:{sx(v)}%">{("+" if v>0 else "−" if v<0 else "")}{abs(v)}%</span>' for v in(-4,-2,0,2,4,6))}</div>
<div style="text-align:center;font-size:12px;color:#64748B;margin-top:26px">산타 구간 7거래일 등락</div>
<div class="two"><div><span>산타가 온 58번</span><b class="v">평균 {f1(av(pos))}</b>그 뒤 석 달 {up(pos)}번 상승({up(pos)/58*100:.0f}%)</div><div><span>산타가 안 온 18번</span><b class="v">평균 {f1(av(neg))}</b>그 뒤 석 달 {up(neg)}번 상승(50%)</div></div>
<p class="nt">산타 구간 자체는 76번 중 58번 올랐고 평균 +1.25%였어요. 그 평균만큼만 올라도 7,470이라 7,428을 넘어요. 다만 2023년 말부터는 3년 내리 산타가 오지 않았어요.</p>

<h2>쌍바닥 선을 넘은 뒤 석 달</h2>
<p class="sub2">지금처럼 고점에서 8% 넘게 빠진 뒤 비슷한 높이의 바닥을 두 번 찍고, 그 사이 고점을 종가로 넘은 날부터 쟀어요.</p>
{bars}
<p class="nt">나머지 20번은 선을 못 넘었고, 그중 17번은 두 바닥이 먼저 깨졌어요. 이번에 그 바닥은 종가 6,893이에요. 11번뿐이라 확률로 믿기엔 적어요.</p>

<h2>1분기에 볼 날짜</h2>
<div class="cal"><b>12/24(목) 밤</b><span>산타 구간 첫날. 미국장 새벽 3시 조기 마감</span><b>1/6(수) 새벽</b><span>산타 구간 마지막 종가(미국 1/5). 시나리오 2·3 첫 판정</span><b>1/8(금) 밤</b><span>12월 고용보고서</span><b>1/13(수) 밤</b><span>12월 소비자물가(CPI)</span><b>1/28(목) 새벽</b><span>FOMC 금리 결정</span><b>3/18(목) 새벽</b><span>FOMC 금리 결정 + 새 금리 전망</span></div>

<h2>읽을 때 주의할 점</h2>
<ul class="warn"><li>세 시나리오는 유튜브 ‘경제명탐정’이 정리한 틀이고, 과거 기록은 더블샷이 따로 계산했어요.</li><li>원래 그림엔 어느 이동평균선인지 없어요. 이 글은 50일 평균으로 정했어요.</li><li>쌍바닥은 정하는 기준에 따라 횟수가 달라져요. 빠진 폭과 두 바닥의 높이 차이를 바꿔 다시 재도 선을 넘은 뒤 평균은 +3.9~4.2%였어요.</li><li>과거 기록이지 예측이 아니고, 매매 권유도 아니에요.</li></ul>
<details><summary>어떻게 계산했나요</summary>야후 S&amp;P 500 일봉(1950년~), 배당 제외. 산타 구간은 그해 마지막 5거래일과 다음 해 첫 2거래일이고, 그 직전 종가와 비교해요(이번 기준은 12/23 종가 7,378.44). 그 뒤 석 달은 58거래일로, 올해 1/5부터 3/31까지와 같은 길이예요. 쌍바닥은 1년 고점보다 8% 이상 낮은 종가 바닥 두 개가 10~60거래일 간격, 3% 이내 높이 차이로 있고 사이에 5% 이상 반등한 경우예요. 두 번째 바닥 뒤 60거래일 안에 종가가 사이 고점(장중)을 넘으면 ‘넘었다’로 셌어요.</details>
<details class="src"><summary>출처</summary><a href="https://www.investing.com/news/stock-market-news/santa-claus-rally-outlook-for-2026-what-76-years-of-sp-500-data-show-93CH-5081994">Investing.com 산타랠리 76년 기록</a> · <a href="https://en.wikipedia.org/wiki/Santa_Claus_rally">산타랠리 정의(위키백과)</a> · <a href="https://www.mt.co.kr/article/2026121921411247997">머니투데이 12/21</a> · <a href="https://thetradingtools.substack.com/p/the-s-and-p-500-made-a-double-bottom">The Trading Tools 쌍바닥 12/17</a> · <a href="https://www.zerohedge.com/markets/double-bottom-death-cross-and-7381-line-decides-everything">랜스 로버츠 12/20</a> · <a href="https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm">연준 회의 일정</a> · <a href="https://www.bls.gov/schedule/2027/01_sched_list.htm">미국 노동통계국 일정</a></details>
</div>

<span class="lab">③ 매일 이렇게 바뀌어요 (예시 문구, 실제 결과 아님)</span>
<div class="exm"><div><b>산타 구간 중</b><br>홈 줄: 지금은 0,000 · 7,428까지 0.0% 남음 · 산타 구간 3일째 +0.0%</div><div><b>7,428을 종가로 넘은 날</b><br>홈 줄: “7,428을 넘었다, 이제 지키는지 볼 차례” · 시나리오 1 카드가 ‘지금 여기’로 켜져요.</div><div><b>1/5 종가가 나온 날</b><br>산타 구간 결과가 굳고, 못 넘었으면 시나리오 2나 3이 켜져요. 그 뒤로도 3월 말까지 매일 다시 판정해요.</div></div>
</div><div id="tp"></div>
<script>var D={js},tp=document.getElementById('tp'),mc=document.getElementById('mc'),cx=document.getElementById('cxl');
function sh(h,x,y){{tp.innerHTML=h;tp.className='on';var w=tp.offsetWidth,e=tp.offsetHeight;tp.style.left=Math.min(Math.max(8,x-w/2),innerWidth-w-8)+'px';tp.style.top=(y-e-14<8?y+18:y-e-14)+'px'}}
function hd(){{tp.className='';cx.style.opacity=0}}
var f=function(v){{return Math.round(v).toLocaleString('en-US')}};
mc.addEventListener('pointermove',function(e){{var r=mc.getBoundingClientRect(),i=Math.max(0,Math.min(D.d.length-1,Math.round((e.clientX-r.left)/r.width*(D.d.length-1)))),d=D.d[i],t=(+d.slice(5,7))+'/'+(+d.slice(8));cx.style.left=i/(D.d.length-1)*100+'%';cx.style.opacity=1;
if(i<D.n)sh('<b>'+t+' 종가 '+f(D.c[i])+'</b><br>7,428보다 '+(D.c[i]>7428?'+':'−')+Math.abs((D.c[i]/7428-1)*100).toFixed(1)+'%',e.clientX,e.clientY);else{{var q=D.q[i-D.n+1];sh('<b>'+t+(i<D.n+7?' · 산타 구간 '+(i-D.n+1)+'일째':'')+'</b>'+['계속 상승','박스권','다시 하락'].map(function(n,k){{return '<br>'+(k+1)+' '+n+' '+f(q[k])}}).join(''),e.clientX,e.clientY)}}}});
mc.addEventListener('pointerleave',hd);
document.querySelectorAll('[data-t]').forEach(function(e){{var s=function(){{var r=e.getBoundingClientRect(),a=e.dataset.t.split('|');sh('<b>'+a[0]+'</b><br>'+a[1]+'<br>'+a[2],r.left+5,r.top)}};e.addEventListener('pointerenter',s);e.addEventListener('focus',s);e.addEventListener('click',s);e.addEventListener('pointerleave',hd);e.addEventListener('blur',hd)}});
var SS=document.querySelectorAll('[data-s]'),pin='';function on(k){{k?mc.dataset.on=k:mc.removeAttribute('data-on');document.querySelectorAll('.sc').forEach(function(c){{c.classList.toggle('on',c.dataset.s===k)}})}}
SS.forEach(function(e){{e.addEventListener('pointerenter',function(v){{if(v.pointerType==='mouse')on(e.dataset.s)}});e.addEventListener('pointerleave',function(v){{if(v.pointerType==='mouse')on(pin)}});e.addEventListener('click',function(){{pin=pin===e.dataset.s?'':e.dataset.s;on(pin);var t=mc.getBoundingClientRect();if(pin&&(t.top<0||t.bottom>innerHeight))mc.scrollIntoView({{block:'start',behavior:'smooth'}})}})}});
addEventListener('scroll',hd,{{passive:true}});</script></body></html>'''
open("docs/prototypes/2026-12-24-santa-7428.html","w").write(html)
