# VCP 관찰 목록 시안 — 지금 돌파 관찰 목록(11/27 발행본, 실제 템플릿) + VCP 묶음(11/25 종가 실측)
import sys, json, re
from pathlib import Path
S=Path(sys.argv[1]); ROOT=Path.cwd(); sys.path.insert(0,str(ROOT/"scripts"))
import generate_html as gh
from sections_us import _bw_meter, _bw_summary, _md
snap=json.loads((ROOT/"web/briefings/2026-11-27/us/analysis_snapshot.json").read_text())
ctx=gh.build_breakout_watch({"breakout_watch":snap["breakout_watch"]})
qul=gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
st=json.loads((S/"vcp_state.json").read_text())
KO={"TRGP":"타르가 리소스","AMCR":"앰코","CVX":"셰브론","RVTY":"레비티","BNY":"뉴욕멜론은행","CNC":"센틴","HST":"호스트 호텔스 & 리조트","LLY":"일라이 릴리"}
sg=lambda v:("0.0" if round(v,1)==0 else (f"+{v:.1f}" if v>0 else f"−{abs(v):.1f}"))+"%"
cl=lambda v:"up" if round(v,1)>0 else "dn" if round(v,1)<0 else ""
dep=lambda d:"".join(f'<i style="height:{max(3,round(x/max(d)*14))}px"></i>' for x in d)
ctr=lambda d:f'<span class="ctr" title="흔들림 {" → ".join(f"{x:g}%" for x in d)}"><span class="bars">{dep(d)}</span>흔들림 {" → ".join(f"{round(x)}" for x in d)}%</span>'
rows=[]
for r in st["today"]:
    r["name"]=KO[r["t"]]; r["entry"]=r["entry"]
held=sum(1 for r in st["today"] if r["below"] is None)
if st["today"]:
    rows.append(f'<tr class="g"><td colspan="4"><span class="ic-tag fact">오늘 돌파</span><span class="pm-asof">돌파한 가격 대비 · 종가도 넘음 {held} · 장중만 {len(st["today"])-held}</span></td></tr>')
    for r in st["today"]:
        m=_bw_meter(r["stop"],r["pivot"],r["close"]); tostop=abs(r["stop"]/r["close"]-1)*100
        sub=f'{r["t"]} · ' + (f'기준선 ${r["pivot"]:.2f} 위' if r["below"] is None else ('장중만 · 기준선 바로 아래' if r["below"]<0.1 else f'장중만 · 기준선보다 {r["below"]:.1f}% 아래'))
        rows.append(f'<tr class="hasx {"weak" if r["below"] is not None else ""}"><td><b>{r["name"]}</b><small>{sub}</small></td><td class="{cl(r["pct"])}">{sg(r["pct"])}</td>'
                    f'<td><span class="bw2-m"><i style="width:{m["fill"]}%" class="{"over" if m["over"] else ""}"></i><s style="left:{m["mark"]}%"></s></span></td><td class="mu">손절까지<br>{tostop:.1f}%</td></tr><tr class="cx"><td colspan="4">{ctr(r["dep"])}</td></tr>')
if st["wait"]:
    rows.append('<tr class="g"><td colspan="4"><span class="ic-tag fact">기다리는 중</span><span class="pm-asof">마지막 고점까지 남은 % · 넘으면 손절선(마지막 바닥 아래)</span></td></tr>')
    for r in sorted(st["wait"],key=lambda r:r["to_pivot"]):
        m=_bw_meter(r["stop"],r["pivot"],r["close"])
        rows.append(f'<tr class="hasx"><td><b>{KO[r["t"]]}</b><small>{r["t"]} · 고점 ${r["pivot"]:.2f}</small></td><td class="mu">{r["to_pivot"]:.1f}%<small>남음</small></td>'
                    f'<td><span class="bw2-m"><i style="width:{m["fill"]}%"></i><s style="left:{m["mark"]}%"></s></span></td><td class="mu">넘으면 손절<br>${r["stop"]:.2f} (−{r["stop_pct"]:.1f}%)</td></tr><tr class="cx"><td colspan="4">{ctr(r["dep"])}</td></tr>')
tr=[r for r in st["track"] if r["state"]=="live"]+[r for r in st["track"] if r["state"]!="live"]
done=[r for r in tr if r["state"]!="live"]
lab={"live":"{}거래일째 진행","stop":"손절로 끝 · {}거래일","exit":"추세 끝 · {}거래일"}
if tr:
    rows.append(f'<tr class="g"><td colspan="4"><span class="ic-tag fact">그 뒤 결과</span><span class="pm-asof">돌파한 가격 대비 · 진행 {len(tr)-len(done)} · 끝 {len(done)}</span></td></tr>')
    for r in tr:
        rows.append(f'<tr class="{"" if r["state"]=="live" else "weak"}"><td><b>{KO[r["t"]]}</b><small>{r["t"]} · {_md(r["from_"])} 돌파 · 손절폭 {(1-r["stop"]/r["entry"])*100:.1f}%</small></td>'
                    f'<td class="{cl(r["pct"])}">{sg(r["pct"])}</td><td colspan="2" class="mu">{lab[r["state"]].format(r["days"])}</td></tr>')
say=_bw_summary([dict(r,name=KO[r["t"]]) for r in st["today"]], tr)
vcp_body=f'''
  <p class="bw2-say">{say}</p>
  <div class="bw2-box"><table class="bw2-tbl"><tbody>{"".join(rows)}</tbody></table></div>
  <p class="bw-note">흔들림 = 고점에서 다음 바닥까지 내려간 폭(오래된 것부터, 진한 막대가 마지막). 막대 = 손절선(왼쪽 끝)에서 기준선(점선)까지 지금 가격의 위치.</p>
  <details class="bw-fine"><summary>근거와 면책 고지</summary><div class="bw-honest"><b>이 규칙의 과거 성적</b> — 2016년부터 S&amp;P 500에서 돌파 때 샀다면 1,427번, 한 번 평균 +0.22R(2025년 제외 +0.27R), 이긴 비율 37%였어요. 같은 추세 종목을 아무 날에나 산 경우(+0.16R, 29%)보다 조금 나았지만, <b>2021년 이후만 보면 +0.09R로 아무 날(+0.21R)보다 못했어요.</b> 종목을 고르는 힘이 확인된 목록이 아니에요.</div><p>200일선 위·200일선 상승·50일선이 200일선 위, 52주 고점에서 25% 안·52주 저점에서 30% 이상, 최근 6개월 안 흔들림이 2번 이상이고 매번 앞보다 15% 넘게 얕음(처음 40% 이하·마지막 10% 이하), 최근 10일 평균 거래량이 50일 평균보다 적음(마크 미너비니의 VCP를 일봉 규칙으로 옮긴 것). 넘을 선은 마지막 흔들림의 고점, 손절선은 마지막 바닥 바로 아래, 추세 끝은 20일 최저가를 깰 때예요. 지금 S&amp;P 500에 남은 종목으로 시험해 실제보다 좋게 나왔을 수 있어요. 매수 권유가 아니에요.</p></details>'''
# 지금 섹션에서 머리·소개 걷어내고 본문만
qul=re.sub(r'\s*<details class="bw2-how">.*?</details>','',qul,flags=re.S)
q_inner=re.sub(r'^\s*<div class="open-section bw-section">\s*<div class="open-section__title">.*?</div>\s*<p class="bw-intro">.*?</p>','',qul,flags=re.S).rsplit('</div>',1)[0]
css=Path(S/"css.txt").read_text()
TAB='''<div class="seg" role="tablist"><button class="on" data-k="q">급등 뒤 쉬는 종목 <small>쿨라매기</small></button><button data-k="v">흔들림 줄어든 종목 <small>VCP</small></button></div>'''
A=f'''<div class="open-section bw-section">
  <div class="open-section__title">🔭 돌파 관찰 목록 <button class="info-icon-btn" data-modal-open="bw-guide" aria-label="읽는 법">?</button> <span class="bw-asof">S&amp;P 500 · 11/25(수) 종가 기준</span></div>
  <p class="bw-intro">오르던 종목이 쉬었다가 최근 고점을 넘는지, 넘은 뒤 어떻게 됐는지 두 가지 규칙으로 지켜봐요.</p>
  {TAB}
  <div class="pane" data-k="q">{q_inner}</div>
  <div class="pane" data-k="v" hidden>{vcp_body}</div>
</div>'''
QB=qul.replace('🔭 돌파 관찰 목록 <span', '🔭 돌파 관찰 목록 <button class="info-icon-btn" data-modal-open="bw-guide" aria-label="읽는 법">?</button> <span')
B=f'''{QB}
<div class="open-section bw-section">
  <div class="open-section__title">📐 VCP 관찰 목록 <button class="info-icon-btn" data-modal-open="bw-guide" aria-label="읽는 법">?</button> <span class="bw-asof">S&amp;P 500 · 11/25(수) 종가 기준</span></div>
  <p class="bw-intro">쉴 때마다 흔들림이 줄어든 종목이 마지막 고점을 넘는지, 넘은 뒤 어떻게 됐는지 지켜봐요.</p>
  {vcp_body}
</div>'''
page=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>VCP 관찰 목록 시안</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<style>{css}
.wrap{{max-width:680px;margin:0 auto;padding:20px 16px 60px}}
.proto-h{{font-size:20px;font-weight:800;margin:0 0 4px}}.proto-p{{font-size:13px;color:var(--muted);margin:0 0 14px;line-height:1.6}}
.vt{{display:flex;gap:6px;margin:0 0 6px}}.vt button{{border:1px solid var(--hairline);background:var(--canvas);border-radius:999px;padding:6px 14px;font:inherit;font-size:13px;font-weight:700;color:var(--muted);cursor:pointer}}.vt button.on{{background:var(--ink);color:var(--canvas);border-color:var(--ink)}}
.seg{{display:flex;gap:4px;background:var(--surface-inset);border-radius:12px;padding:4px;margin:0 0 12px}}
.seg button{{flex:1;border:0;background:transparent;border-radius:9px;padding:8px 6px;font:inherit;font-size:13px;font-weight:700;color:var(--muted);cursor:pointer;line-height:1.3}}
.seg button small{{display:block;font-size:11px;font-weight:500}}
.seg button.on{{background:var(--canvas);color:var(--ink);box-shadow:var(--s1)}}
.bw2-tbl tr.hasx td{{padding-bottom:4px}}.bw2-tbl tr.cx td{{border-top:0;padding:0 0 12px}}.bw2-tbl tr.weak + tr.cx .ctr{{opacity:.6}}
.ctr{{display:flex;align-items:center;gap:6px;white-space:nowrap;font-size:11.5px;font-weight:600;color:var(--ink)}}
.ctr .bars{{display:inline-flex;align-items:flex-end;gap:2px;height:14px}}
.ctr .bars i{{display:block;width:5px;border-radius:1px;background:var(--muted);opacity:.45}}
.ctr .bars i:last-child{{background:var(--ink);opacity:1}}
.info-icon-btn,.info-modal__close{{border:0;padding:0;cursor:pointer;font-family:inherit}}.info-modal__close{{background:transparent}}
.info-modal{{max-height:calc(100vh - 40px);overflow:auto}}.info-modal__body b{{color:var(--ink)}}.info-modal__body p{{margin:0 0 8px}}
.gd-bars{{background:var(--surface-soft);border-radius:10px;padding:12px;margin:4px 0 8px;display:grid;gap:10px}}
.gd-row{{display:grid;grid-template-columns:110px 1fr;gap:10px;align-items:center;font-size:12.5px}}
.gd-row b.ok{{color:var(--ok)}}.gd-row b.am{{color:#D98A0B}}
.gd-axis{{display:flex;justify-content:space-between;font-size:11px;color:var(--muted)}}
.gd-s{{font-size:12px}}.gd-ul{{margin:0 0 10px;padding-left:16px;display:grid;gap:6px}}
.note{{font-size:12.5px;color:var(--muted);background:var(--canvas);border:1px dashed var(--hairline);border-radius:10px;padding:10px 12px;margin:14px 0 0;line-height:1.6}}
</style></head><body><div class="wrap">
<h1 class="proto-h">VCP 관찰 목록 시안</h1>
<p class="proto-p">미국 브리핑 '돌파 관찰 목록'에 VCP 규칙을 더하는 두 가지 방법이에요. 쿨라매기 쪽은 11/27 발행본을 실제 템플릿으로 그렸고, VCP 쪽은 11/25 종가 실측으로 계산했어요(시안이라 수집기 연결 전).</p>
<div class="vt"><button class="on" data-v="A">A안 · 한 상자 안에서 탭</button><button data-v="B">B안 · 섹션을 따로</button></div>
<div class="variant" data-v="A">{A}</div>
<div class="variant" data-v="B" hidden>{B}</div>
<p class="note">두 규칙이 고르는 종목은 거의 겹치지 않아요(2016년부터 VCP 1,427건 중 같은 종목·1주 안 돌파 8건). 그래서 조건을 섞지 않고 목록을 나눠요.</p>
</div>
<div class="info-modal-backdrop" id="bw-guide"><div class="info-modal" role="dialog" aria-modal="true" aria-labelledby="bw-guide-t">
<button class="info-modal__close" data-modal-close="bw-guide" aria-label="닫기"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></button>
<div class="info-modal__title" id="bw-guide-t">돌파 관찰 목록 읽는 법</div>
<div class="info-modal__body">
<p><b>막대</b>는 손절선부터 기준선까지 중 지금 가격이 어디쯤인지예요.</p>
<div class="gd-bars">
 <div class="gd-row"><span class="bw2-m"><i style="width:100%" class="over"></i><s style="left:87%"></s></span><span><b class="ok">초록</b> 지금 가격이 기준선 <b>위</b>(넘었어요)</span></div>
 <div class="gd-row"><span class="bw2-m"><i style="width:62%"></i><s style="left:87%"></s></span><span><b class="am">주황</b> 아직 기준선 <b>아래</b></span></div>
 <div class="gd-axis"><span>← 왼쪽 끝 = 손절선</span><span>점선 = 기준선(넘을 고점)</span></div>
</div>
<p class="gd-s">주황 막대가 길수록 기준선에 가깝고, 짧을수록 손절선에 가까워요. 오르내림 색(빨강·파랑)과 헷갈리지 않게 초록·주황을 써요.</p>
<p><b>세 묶음</b></p>
<ul class="gd-ul">
 <li><b>기다리는 중</b> — 조건을 채우고 아직 기준선을 넘지 않은 종목. %는 기준선까지 남은 거리, 오른쪽은 넘었을 때의 손절선이에요.</li>
 <li><b>오늘 돌파</b> — 오늘 기준선을 넘은 종목. %는 돌파한 가격 대비, 오른쪽은 지금 가격에서 손절선까지 거리예요. 장중에만 넘고 종가가 아래면 흐리게 보여요.</li>
 <li><b>그 뒤 결과</b> — 앞서 돌파한 종목이 돌파한 가격에서 얼마나 움직였는지예요. 손절선을 깨거나 20일 최저가를 깨면 끝나고, 끝난 줄은 흐리게 보여요.</li>
</ul>
<p><b>두 가지 규칙</b></p>
<ul class="gd-ul">
 <li><b>급등 뒤 쉬는 종목(쿨라매기)</b> — 한두 달 크게 오른 뒤 2주쯤 좁게 쉬는 종목. 기준선은 최근 10일 최고가, 손절선은 하루 평균 움직임의 두 배 아래예요.</li>
 <li><b>흔들림 줄어든 종목(VCP)</b> — 쉴 때마다 흔들림이 줄어든 종목(예: 18% → 8% → 4%). 작은 막대가 그 흔들림이고 진한 막대가 마지막이에요. 기준선은 마지막 흔들림의 고점, 손절선은 마지막 바닥 바로 아래예요.</li>
</ul>
<p class="gd-s">사라는 신호가 아니라, 규칙을 그대로 따랐다면 어떻게 됐는지 빠짐없이 남기는 기록이에요. 과거 성적은 각 목록 맨 아래 '근거와 면책 고지'에 있어요.</p>
</div></div></div><script>
document.querySelectorAll('.vt button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('.vt button').forEach(x=>x.classList.toggle('on',x===b));document.querySelectorAll('.variant').forEach(v=>v.hidden=v.dataset.v!==b.dataset.v)}});
document.querySelectorAll('.seg button').forEach(b=>b.onclick=()=>{{const s=b.closest('.bw-section');s.querySelectorAll('.seg button').forEach(x=>x.classList.toggle('on',x===b));s.querySelectorAll('.pane').forEach(p=>p.hidden=p.dataset.k!==b.dataset.k)}});
document.querySelectorAll('[data-modal-open]').forEach(b=>b.onclick=()=>document.getElementById(b.dataset.modalOpen).classList.add('is-open'));
document.querySelectorAll('.info-modal-backdrop').forEach(m=>m.onclick=e=>{{if(e.target===m||e.target.closest('[data-modal-close]'))m.classList.remove('is-open')}});
document.addEventListener('keydown',e=>{{if(e.key==='Escape')document.querySelectorAll('.info-modal-backdrop.is-open').forEach(m=>m.classList.remove('is-open'))}});
</script></body></html>'''
out=ROOT/"docs/prototypes/2026-11-29-vcp-watch.html"; out.write_text(page); print(out, len(page))
