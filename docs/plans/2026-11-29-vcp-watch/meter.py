# 돌파 관찰 목록 막대 모양 시안 — 지금(막대) / 안1 점과 눈금 / 안2 칸 채우기. 데이터는 11/27 발행본.
import sys, json, re
from pathlib import Path
S=Path(sys.argv[1]); ROOT=Path.cwd(); sys.path.insert(0,str(ROOT/"scripts"))
import generate_html as gh
snap=json.loads((ROOT/"web/briefings/2026-11-27/us/analysis_snapshot.json").read_text())
ctx=gh.build_breakout_watch({"breakout_watch":snap["breakout_watch"]})
b=ctx["bw"]
html=gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
html=re.sub(r'\s*<details class="bw2-how">.*?</details>','',html,flags=re.S)
pts=[(r["stop"],r["line"],r["close"]) for r in b["today"]]+[(r["stop"],r["pivot"],r["close"]) for r in b["wait"]]
SPAN=re.compile(r'<span class="bw2-m" aria-hidden="true">.*?</span>',re.S)
def money(v): return f"${v:,.2f}" if v<1000 else f"${v:,.0f}"
def v1(stop,line,close):
    r=(close-stop)/(line-stop); pos=max(0,min(1.15,r))/1.15*100; mk=100/1.15; over=close>=line
    return (f'<span class="m1"><span class="rail"></span><span class="seg" style="left:0;width:{pos:.1f}%"></span>'
            f'<i class="tk st" style="left:0"></i><i class="tk pv" style="left:{mk:.1f}%"></i>'
            f'<b class="dot {"ok" if over else "am"}" style="left:{pos:.1f}%"></b>'
            f'<em class="lb l" style="left:0">손절 {money(stop)}</em><em class="lb r" style="left:{mk:.1f}%">기준 {money(line)}</em></span>')
def v2(stop,line,close):
    r=(close-stop)/(line-stop); n=8; extra=2
    filled=max(0,min(n+extra,int(r*n+1e-9)+ (1 if r>0 else 0)))  # 지금 가격이 들어 있는 칸까지 채운다
    over=close>=line; cells=[]
    for k in range(n+extra):
        cls="on "+("ok" if over else "am") if k<filled else ""
        if k>=n: cls+=" beyond"
        cells.append(f'<i class="{cls.strip()}"></i>')
        if k==n-1: cells.append('<s></s>')
    left='기준선 위' if over else ('바로 아래' if filled>=n else f'{n-filled}칸 남음')
    return f'<span class="m2">{"".join(cells)}</span><em class="m2t">{left}</em>'
def swap(fn):
    it=iter(pts); return SPAN.sub(lambda m: fn(*next(it)), html)
css=(S/"css.txt").read_text()
page=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>돌파 막대 모양 시안</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<style>{css}
.wrap{{max-width:680px;margin:0 auto;padding:20px 16px 60px}}
.proto-h{{font-size:20px;font-weight:800;margin:0 0 4px}}.proto-p{{font-size:13px;color:var(--muted);margin:0 0 14px;line-height:1.6}}
.vt{{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 6px}}.vt button{{border:1px solid var(--hairline);background:var(--canvas);border-radius:999px;padding:6px 14px;font:inherit;font-size:13px;font-weight:700;color:var(--muted);cursor:pointer}}.vt button.on{{background:var(--ink);color:var(--canvas);border-color:var(--ink)}}
.desc{{font-size:12.5px;color:var(--muted);background:var(--canvas);border:1px dashed var(--hairline);border-radius:10px;padding:10px 12px;margin:10px 0 0;line-height:1.6}}
/* 안1 점과 눈금 */
.m1{{position:relative;display:block;height:40px;min-width:90px}}
.m1 .rail{{position:absolute;left:0;right:0;top:19px;height:2px;background:var(--hairline);border-radius:1px}}
.m1 .seg{{position:absolute;top:19px;height:2px;background:var(--muted);opacity:.35}}
.m1 .tk{{position:absolute;top:14px;height:12px;width:0}}.m1 .tk.st{{border-left:2px solid var(--muted)}}.m1 .tk.pv{{border-left:2px dashed var(--ink)}}
.m1 .dot{{position:absolute;top:14px;width:12px;height:12px;margin-left:-6px;border-radius:50%;border:2px solid var(--canvas);box-shadow:0 0 0 1px rgba(0,0,0,.08)}}
.m1 .dot.ok{{background:var(--ok)}}.m1 .dot.am{{background:#F5A524}}
.m1 .lb{{position:absolute;font-style:normal;font-size:10px;line-height:1.2;color:var(--muted);white-space:nowrap}}
.m1 .lb.l{{top:28px}}.m1 .lb.r{{top:0;transform:translateX(-100%)}}
/* 안2 칸 채우기 */
.m2{{display:flex;align-items:center;gap:2px;min-width:90px}}
.m2 i{{flex:1;height:10px;border-radius:2px;background:var(--surface-inset)}}
.m2 i.beyond{{flex:.8;background:transparent;border:1px dashed var(--hairline);height:8px}}
.m2 i.on.am{{background:#F5A524}}.m2 i.on.ok{{background:var(--ok);border-color:var(--ok)}}
.m2 s{{width:0;height:16px;border-left:2px dashed var(--ink);margin:0 1px}}
.m2t{{display:block;margin-top:4px;font-style:normal;font-size:10.5px;color:var(--muted);text-align:right}}
</style></head><body><div class="wrap">
<h1 class="proto-h">돌파 막대 모양 시안</h1>
<p class="proto-p">같은 데이터(11/27 발행본, 11/25 종가)로 막대 모양만 바꿔 봤어요. 위 버튼으로 바꿔 보세요.</p>
<div class="vt"><button class="on" data-v="0">지금 · 막대</button><button data-v="1">안 1 · 점과 눈금</button><button data-v="2">안 2 · 칸 채우기</button></div>
<div class="variant" data-v="0">{html}<p class="desc">지금 모양 — 손절선(왼쪽 끝)부터 지금 가격까지 칠하고 기준선은 점선. 초록 = 기준선 위, 주황 = 아래.</p></div>
<div class="variant" data-v="1" hidden>{swap(v1)}<p class="desc">안 1 — 가는 선 위에 손절선(실선 눈금)·기준선(점선 눈금)과 그 가격을 적고, 지금 가격을 점 하나로 찍어요. 점 색이 초록이면 기준선 위, 주황이면 아래. 가격이 바로 보여 '어디서 손절인지'를 표 오른쪽까지 안 봐도 돼요.</p></div>
<div class="variant" data-v="2" hidden>{swap(v2)}<p class="desc">안 2 — 손절선부터 기준선까지를 8칸으로 나눠, 지금 가격이 몇 번째 칸에 있는지 채워요. 기준선(점선)을 넘으면 뒤의 점선 칸까지 초록으로 차요. 아래에 '2칸 남음'처럼 한마디를 붙여요.</p></div>
</div><script>
document.querySelectorAll('.vt button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('.vt button').forEach(x=>x.classList.toggle('on',x===b));document.querySelectorAll('.variant').forEach(v=>v.hidden=v.dataset.v!==b.dataset.v)}});
</script></body></html>'''
out=ROOT/"docs/prototypes/2026-11-29-breakout-meter-variants.html"; out.write_text(page); print(out, len(pts))
