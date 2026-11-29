# 실전 기록판 시안 — 지금 브리핑 섹션(실제 템플릿·CSS) 각 탭 맨 위에 기록판을 얹는다
import sys, json, re
from pathlib import Path
S=Path(sys.argv[1]); ROOT=Path.cwd(); sys.path.insert(0,str(ROOT/"scripts"))
import generate_html as gh
d=json.loads((S/"sb_data.json").read_text())
payload=json.loads((S/"bw_payload.json").read_text())
ctx=gh.build_breakout_watch({"breakout_watch":payload}); env=gh.make_env()
sec=env.get_template("sections/breakout_watch.html").render(**ctx)
modal=env.get_template("sections/_modals.html").render(**ctx)
def man(x): s=f"{abs(x):,.0f}" if abs(x)>=10 else f"{abs(x):.1f}"; return ("−" if x<0 else "+")+s+"만 원"
def pct(x): return ("−" if x<0 else "+")+f"{abs(x):.1f}%"
md=lambda s:f"{int(s[5:7])}/{int(s[8:10])}"
cl=lambda x:"up" if x>0 else "dn" if x<0 else ""
def chart(cum):
    ys=[0]+[c[1] for c in cum]+[c[2] for c in cum]; lo,hi=min(ys),max(ys); pad=(hi-lo)*.08 or 1; lo-=pad; hi+=pad
    n=len(cum); X=lambda k:k/(n)*100; Y=lambda v:(hi-v)/(hi-lo)*100
    a=" ".join(f"{X(k+1):.1f},{Y(c[1]):.1f}" for k,c in enumerate(cum)); b=" ".join(f"{X(k+1):.1f},{Y(c[2]):.1f}" for k,c in enumerate(cum))
    z=Y(0); last=cum[-1]
    ya,yb=Y(last[1]),Y(last[2])
    if abs(ya-yb)<14: (ya,yb)=(ya-7,yb+7) if ya<yb else (ya+7,yb-7)
    return (f'<div class="sb-chart"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
            f'<line x1="0" x2="100" y1="{z:.1f}" y2="{z:.1f}" class="z"/><polyline points="0,{z:.1f} {b}" class="spy"/><polyline points="0,{z:.1f} {a}" class="me"/></svg>'
            f'<em class="lb me" style="top:{ya:.0f}%">이 규칙 <b class="{cl(last[1])}">{man(last[1])}</b></em>'
            f'<em class="lb spy" style="top:{yb:.0f}%">SPY <b class="{cl(last[2])}">{man(last[2])}</b></em>'
            f'<span class="ax l">{md(d["start"])}</span><span class="ax r">{md(cum[-1][0])}</span></div>')
def board(x):
    wins=round(x["n"]*x["win"]/100); gap=x["avg"]-x["spy"]
    say=(f'끝난 {x["n"]}번 중 {wins}번 이겼어요. 같은 날짜에 SPY를 샀다면 평균 {pct(x["spy"])}였는데, 이 규칙은 {pct(x["avg"])}로 '
         f'{abs(gap):.1f}%p {"높았어요" if gap>0 else "낮았어요"}.' + (f' 지금 진행 중 {x["live"]}번(평균 {pct(x["live_avg"])}).' if x["live"] else ""))
    return f'''<div class="sb">
  <div class="sb-h"><span class="ic-tag fact">실전 기록</span><span class="pm-asof">{md(d["start"])}부터 · 그날 나온 신호를 그대로 남겨요</span></div>
  <div class="sb-kpi">
    <div><b>{x["n"]}번</b><small>끝난 매매</small></div>
    <div><b>{x["win"]}%</b><small>이긴 비율</small></div>
    <div><b class="{cl(x["avg"])}">{pct(x["avg"])}</b><small>한 번 평균</small></div>
    <div><b class="{cl(x["spy"])}">{pct(x["spy"])}</b><small>같은 날짜 SPY</small></div>
  </div>
  <p class="sb-cap">매번 100만 원씩 샀다면 — 누적 손익</p>
  {chart(x["cum"])}
  <p class="sb-say">{say}</p>
  <p class="sb-x">가장 큰 이익 {x["best"][0]} {pct(x["best"][1])} · 가장 큰 손실 {x["worst"][0]} {pct(x["worst"][1])}</p>
</div>'''
EMPTY='''<div class="sb">
  <div class="sb-h"><span class="ic-tag fact">실전 기록</span><span class="pm-asof">12/1부터 · 그날 나온 신호를 그대로 남겨요</span></div>
  <p class="sb-empty">아직 끝난 매매가 없어요. 오늘부터 나오는 신호를 그날 그대로 남기고, 끝나면 여기에 쌓아요.</p>
</div>'''
def inject(html,q,v):
    html=html.replace('<div class="bw-pane" data-bw-pane="q">','<div class="bw-pane" data-bw-pane="q">'+q,1)
    return html.replace('<div class="bw-pane" data-bw-pane="v" hidden>','<div class="bw-pane" data-bw-pane="v" hidden>'+v,1)
A=inject(sec,board(d["q"]),board(d["v"])); B=inject(sec,EMPTY,EMPTY)
B=B.replace('data-modal-open="bw-guide"','data-modal-open="bw-guide-b"')
css=(ROOT/"web/assets/style.css").read_text()
extra='''
.sb{border:1px solid var(--hairline);border-radius:var(--r-lg);background:var(--canvas);padding:14px 16px;margin:0 0 14px}
.sb-h{margin:0 0 10px}.sb-h .ic-tag{margin-right:8px;font-size:12px;padding:3px 10px;background:var(--ink);color:var(--canvas)}
.sb-kpi{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:0 0 12px}
.sb-kpi div{background:var(--surface-soft);border-radius:10px;padding:8px 6px;text-align:center}
.sb-kpi b{display:block;font-size:16px;font-weight:800;font-variant-numeric:tabular-nums;color:var(--ink)}
.sb-kpi b.up{color:var(--up)}.sb-kpi b.dn{color:var(--dn)}
.sb-kpi small{display:block;margin-top:2px;font-size:11px;color:var(--muted)}
.sb-cap{font-size:12px;font-weight:700;color:var(--muted);margin:0 0 4px}
.sb-chart{position:relative;height:96px;margin:0 92px 16px 0}
.sb-chart svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.sb-chart .z{stroke:var(--hairline);stroke-width:1;stroke-dasharray:3 3;vector-effect:non-scaling-stroke}
.sb-chart polyline{fill:none;stroke-width:2;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.sb-chart .me{stroke:var(--ink)}.sb-chart .spy{stroke:var(--muted);stroke-dasharray:4 3;opacity:.8}
.sb-chart .lb{position:absolute;left:100%;margin-left:6px;transform:translateY(-50%);font-style:normal;font-size:11px;color:var(--muted);white-space:nowrap}
.sb-chart .lb b{font-weight:800}.sb-chart .lb b.up{color:var(--up)}.sb-chart .lb b.dn{color:var(--dn)}
.sb-chart .lb.me{color:var(--ink);font-weight:700}
.sb-chart .ax{position:absolute;top:100%;margin-top:3px;font-size:10.5px;color:var(--muted)}.sb-chart .ax.r{right:0}
.sb-say{font-size:13px;line-height:1.65;margin:0 0 4px}.sb-x{font-size:11.5px;color:var(--muted);margin:0}
.sb-empty{font-size:13px;color:var(--muted);background:var(--surface-soft);border-radius:10px;padding:12px;margin:0;line-height:1.6}
.wrap{max-width:680px;margin:0 auto;padding:20px 16px 60px}
.proto-h{font-size:20px;font-weight:800;margin:0 0 4px}.proto-p{font-size:13px;color:var(--muted);margin:0 0 14px;line-height:1.6}
.vt{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 6px}.vt button{border:1px solid var(--hairline);background:var(--canvas);border-radius:999px;padding:6px 14px;font-size:13px;font-weight:700;color:var(--muted)}.vt button.on{background:var(--ink);color:var(--canvas);border-color:var(--ink)}
'''
page=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>실전 기록판 시안</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<style>{css}{extra}</style></head><body><div class="wrap">
<h1 class="proto-h">실전 기록판 시안</h1>
<p class="proto-p">돌파 관찰 목록 각 탭 맨 위에, 그날 나온 신호를 그대로 쌓은 기록을 둬요. 아래 숫자는 <b>9/1부터 기록을 시작했다면</b>을 실제로 계산한 값이에요(산 날 S&amp;P 500에 있던 종목, 11/25 종가까지). 표는 11/25 종가 기준 실제 목록이에요.</p>
<div class="vt"><button class="on" data-v="A">9/1부터 기록했다면</button><button data-v="B">기록 첫날(빈 상태)</button></div>
<div class="variant" data-v="A">{A}</div><div class="variant" data-v="B" hidden>{B}</div>
</div>{modal}
<script>
document.querySelectorAll('.vt button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('.vt button').forEach(x=>x.classList.toggle('on',x===b));document.querySelectorAll('.variant').forEach(v=>v.hidden=v.dataset.v!==b.dataset.v)}});
document.querySelectorAll('[data-bw-tab]').forEach(btn=>btn.onclick=()=>{{const s=btn.closest('.bw-section');s.querySelectorAll('[data-bw-tab]').forEach(b=>b.classList.toggle('on',b===btn));s.querySelectorAll('[data-bw-pane]').forEach(p=>p.hidden=p.dataset.bwPane!==btn.dataset.bwTab)}});
document.querySelectorAll('[data-modal-open]').forEach(b=>b.onclick=()=>document.getElementById('bw-guide').classList.add('is-open'));
document.querySelectorAll('.info-modal-backdrop').forEach(m=>m.onclick=e=>{{if(e.target===m||e.target.closest('[data-modal-close]'))m.classList.remove('is-open')}});
</script></body></html>'''
out=ROOT/"docs/prototypes/2026-11-29-breakout-scoreboard.html"; out.write_text(page); print(out)
