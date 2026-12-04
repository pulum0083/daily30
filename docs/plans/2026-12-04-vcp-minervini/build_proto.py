# 돌파 관찰 목록 VCP 탭 시안(docs/prototypes/2026-12-04-vcp-market-line.html) 만들기 — 실제 템플릿·CSS로 세 장면
import sys, json, copy; sys.path.insert(0,'scripts')
import generate_html as gh, test_vcp_watch as T
env=gh.make_env(); sec=env.get_template("sections/breakout_watch.html")
real=json.load(open('data/breakout_watch.json',encoding='utf-8'))
def render(p): 
    ctx=gh.build_breakout_watch({"breakout_watch":p}); return sec.render(**ctx), ctx
h1,ctx=render(real)
down=copy.deepcopy(real); down["vcp"]["market"]={"up":False,"above200":False,"cross":False}
h2,_=render(down)
fx=T._payload(); fx["vcp"]["market"]={"up":True,"above200":True,"cross":True}
h3,_=render(fx)
modal=env.get_template("sections/_modals.html").render(**ctx)
i=modal.find('id="bw-guide"'); j=modal.rfind('<div',0,i); 
import re
m=re.search(r'<div[^>]*id="bw-guide".*?</div>\s*</div>\s*</div>',modal,re.S)
guide=m.group(0) if m else ''
css=open('web/assets/style.css',encoding='utf-8').read()
cards=[("① 오늘(12/3 종가) — 상승 국면","실제 수집 결과. 오늘 돌파한 종목은 없고 기다리는 중·결과만 있는 날.",h1),
       ("② 같은 날, 상승 국면이 아니라면","S&P 500이 200일선 아래이고 50일선도 200일선 아래인 경우(가상). 주황 점과 그 국면의 과거 성적.",h2),
       ("③ 오늘 돌파가 있는 날 — 11/25 예시","돌파한 날 거래량이 흔들림 줄 끝에 붙어요.",h3)]
body="".join(f'<section class="frame"><h2>{t}</h2><p class="cap">{c}</p><div class="phone">{h}</div></section>' for t,c,h in cards)
html=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>돌파 관찰 목록 · 지금 시장 한 줄 (2026-12-04)</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>{css}
body{{font-family:Pretendard,sans-serif;background:#F2F3F5;margin:0;padding:24px 16px}}
.top{{max-width:1240px;margin:0 auto 20px}} .top h1{{font-size:20px;margin:0 0 6px}} .top p{{color:#6b7280;font-size:13.5px;margin:2px 0}}
.grid{{display:flex;gap:20px;flex-wrap:wrap;justify-content:center;align-items:flex-start;max-width:1240px;margin:0 auto}}
.frame{{width:390px}} .frame h2{{font-size:15px;margin:0 0 4px}} .cap{{font-size:12.5px;color:#6b7280;margin:0 0 10px;min-height:36px}}
.phone{{background:#fff;border-radius:16px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.guide{{max-width:520px;margin:28px auto 0;background:#fff;border-radius:16px;padding:18px}} .guide .info-modal,.guide [id=bw-guide]{{position:static!important;display:block!important;background:none!important}}
.guide .info-modal__box,.guide .modal-box{{position:static!important;transform:none!important;max-height:none!important;box-shadow:none!important}}
</style></head><body>
<div class="top"><h1>🔭 돌파 관찰 목록 — VCP 탭 '지금 시장' 한 줄</h1>
<p>가안: 목록은 그대로 두고, 맨 위에 S&amp;P 500 국면과 그 국면에서의 과거 돌파 성적을 한 줄로 보여줘요.</p>
<p>바뀐 점: 손절 상한 10% → 8% · 돌파한 날 거래량 표시 · 과거 성적 비교값(아무 날 시드 30번 평균) · ? 설명 창 한 줄.</p></div>
<div class="grid">{body}</div>
<div class="guide"><h2 style="font-size:15px;margin:0 0 8px">? 설명 창</h2>{guide}</div>
<script>document.querySelectorAll('.phone').forEach(ph=>ph.querySelectorAll('[data-bw-tab]').forEach(b=>b.onclick=()=>{{
ph.querySelectorAll('[data-bw-tab]').forEach(x=>{{x.classList.toggle('on',x===b);x.setAttribute('aria-selected',x===b)}});
ph.querySelectorAll('[data-bw-pane]').forEach(p=>p.hidden=p.dataset.bwPane!==b.dataset.bwTab)}}));
document.querySelectorAll('details.bw-fine').forEach(d=>d.open=true);</script></body></html>'''
open('docs/prototypes/2026-12-04-vcp-market-line.html','w',encoding='utf-8').write(html)
print(len(guide))
