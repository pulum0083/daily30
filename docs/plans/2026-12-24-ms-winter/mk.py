# 모건스탠리 '반도체 겨울' 시안 HTML을 만드는 스크립트 — 숫자는 prices.json(정규장 공식 종가)에서만 계산한다
import json, math, datetime as dt
from pathlib import Path
HERE = Path(__file__).parent
P = json.load(open(HERE / "prices.json"))
iso = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
ST = {"h": ("SK하이닉스", "000660"), "s": ("삼성전자", "005930")}
PX = {k: [(iso(d), v) for d, v in P[c]] for k, (_, c) in ST.items()}
sg = lambda v, d=1: ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}%"
cl = lambda v: "up" if v > 0 else "dn"
won = lambda v: f"{v/1e4:,.1f}만".replace(".0만", "만")
CALL = [("1", "2021-08-11", "2021년 8월"), ("2", "2024-09-15", "2024년 9월"), ("3", "2026-07-06", "2026년 7월")]
COL = {"1": "#475569", "2": "#B7791F", "3": "#7C3AED"}
def at(k, d): return max(i for i, (x, _) in enumerate(PX[k]) if x <= d)
def addm(d, m):
    y, mo, da = map(int, d.split("-")); mo += m; y += (mo - 1) // 12; mo = (mo - 1) % 12 + 1
    while True:
        try: return dt.date(y, mo, da).isoformat()
        except ValueError: da -= 1
def hz(k, d, m):
    t = addm(d, m)
    return None if t > PX[k][-1][0] else (PX[k][at(k, t)][1] / PX[k][at(k, d)][1] - 1) * 100
def low(k, d, yrs=2):
    i = at(k, d); e = at(k, addm(d, 12 * yrs)); j = min(range(i, e + 1), key=lambda q: PX[k][q][1]); return PX[k][j], (PX[k][j][1] / PX[k][i][1] - 1) * 100, j - i
R = {}
for n, d, _ in CALL:
    for k in ST:
        i = at(k, d); R[n, k] = dict(base=PX[k][i], h={m: hz(k, d, m) for m in (3, 6, 12)}, low=low(k, d), now=(PX[k][-1][1] / PX[k][i][1] - 1) * 100)
        print(n, k, R[n, k])
md = lambda d: f"{int(d[5:7])}/{int(d[8:])}"
# 1) 겹쳐 보기 — 경고한 날 = 0, 360거래일
W = 360; top, bot = 150, -74
def ov(k):
    X = lambda i: round(i / W * 100, 2); Y = lambda v: round((top - v) / (top - bot) * 100, 2)
    g = "".join(f'<i class="g{" z" if v == 0 else ""}" style="top:{Y(v)}%"><s>{sg(v,0) if v else "0%"}</s></i>' for v in (100, 50, 0, -50)); ps = lb = dots = ""
    for n, d, name in CALL:
        i = at(k, d); b = PX[k][i][1]; pts = [(j, (PX[k][i + j][1] / b - 1) * 100) for j in range(0, min(W, len(PX[k]) - 1 - i) + 1)]
        cut = next((j for j, v in pts if v > top), None); use = pts[:cut] if cut else pts
        ps += f'<path class="q{n}" d="M' + " L".join(f"{X(j)},{Y(v)}" for j, v in use) + '"/>'
        ej, ev = use[-1]
        if cut: lb += f'<button class="el q{n}" data-s="{n}" style="left:{X(ej)}%;top:0;transform:translate(calc(-100% - 9px),-4px)"><b>{name}</b> 그래프 위로 ↗</button>'
        elif n == "3": lb += f'<button class="el q{n}" data-s="{n}" style="left:{X(ej)}%;top:{Y(ev)}%;transform:translate(-50%,9px)"><b>{name}</b> 지금 {sg(ev,0)}</button>'
        else: lb += f'<button class="el q{n} r" data-s="{n}" style="left:100%;top:{Y(ev)}%;transform:translate(-100%,-190%)"><b>{name}</b></button>'
        dots += f'<i class="d q{n}" style="left:{X(ej)}%;top:{Y(ev) if not cut else 0}%"></i>'
        (ld, lv), lp, lj = R[n, k]["low"]
        if n in "12" and lj <= W and lp < -8: dots += f'<i class="d q{n} lo" style="left:{X(lj)}%;top:{Y(lp)}%"></i><span class="t q{n}" style="left:{X(lj)}%;top:{Y(lp)}%">{lj}일째 {sg(lp,0)}</span>'
    return f'<div class="ov" data-k="{k}"{"" if k == "h" else " hidden"}>{g}<svg viewBox="0 0 100 100" preserveAspectRatio="none">{ps}</svg>{dots}{lb}<i class="cx"></i></div>'
xax = "".join(f'<em style="left:{j/W*100:.2f}%">{t}</em>' for j, t in ((0, "경고한 날"), (62, "3개월"), (124, "6개월"), (246, "1년"), (340, "1년 5개월")))
# 2) 목표가와 주가(로그)
TG = {"h": [("2021-08-11", 156000, 80000), ("2024-09-15", 260000, 120000), ("2024-10-25", 120000, 130000), ("2025-03-18", 150000, 230000), ("2025-09-21", 260000, 410000), ("2025-11-10", None, 730000), ("2026-01-30", 840000, 1100000), ("2026-08-06", None, 2600000), ("2026-11-09", 2600000, 1600000)],
      "s": [("2021-08-11", 98000, 89000), ("2024-09-15", 105000, 76000), ("2025-03-18", 65000, 70000), ("2025-09-21", 86000, 96000), ("2025-11-10", None, 144000), ("2026-01-30", 170000, 210000), ("2026-08-06", None, 375000), ("2026-11-09", 381000, 309000)]}
def tg(k):
    a, b = dt.date(2021, 7, 1).toordinal(), dt.date(2027, 1, 31).toordinal(); X = lambda d: round((dt.date.fromisoformat(d).toordinal() - a) / (b - a) * 100, 2)
    lo, hi = (60000, 3600000) if k == "h" else (42000, 480000); Y = lambda v: round((math.log(hi) - math.log(v)) / (math.log(hi) - math.log(lo)) * 100, 2)
    tk = (100000, 300000, 1000000, 3000000) if k == "h" else (50000, 100000, 200000, 400000)
    r = [x for i, x in enumerate(PX[k]) if x[0] >= "2021-07-01" and (i % 5 == 0 or i == len(PX[k]) - 1)]
    o = "".join(f'<i class="g" style="top:{Y(v)}%"><s>{won(v)}</s></i>' for v in tk) + '<svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="px" d="M' + " L".join(f"{X(d)},{Y(v)}" for d, v in r) + '"/></svg>'
    for d, x, y in TG[k]:
        pr = PX[k][at(k, d)][1]; c = "k" if x is None else "up" if y > x else "dn"
        if x: o += f'<i class="stm {c}" style="left:{X(d)}%;top:{min(Y(x),Y(y))}%;height:{abs(Y(x)-Y(y)):.2f}%"></i>'
        o += f'<i class="tp {c}" tabindex="0" style="left:{X(d)}%;top:{Y(y)}%" data-t="{d[:4]}.{int(d[5:7])}.{int(d[8:])}|목표가 {won(x)+" → " if x else ""}{won(y)}원|그날 주가 {won(pr)}원 · 목표가가 {sg((y/pr-1)*100,0)}"></i>'
    o += f'<i class="d n" style="left:{X(PX[k][-1][0])}%;top:{Y(PX[k][-1][1])}%"></i>'
    yr = "".join(f'<em style="left:{X(f"{y}-01-01")}%">{y}</em>' for y in range(2022, 2027))
    return f'<div data-k="{k}"{"" if k == "h" else " hidden"}><div class="wr"><div class="ch tg">{o}</div><div class="ax">{yr}</div></div></div>'
# 3) 카드
def cells(n):
    o = '<table class="rt"><tr><th></th><th>3개월</th><th>6개월</th><th>1년</th><th>2년 안 바닥</th></tr>' if n != "3" else '<table class="rt"><tr><th></th><th>3개월</th><th>지금까지</th><th>가장 낮았던 날</th></tr>'
    for k, (nm, _) in ST.items():
        r = R[n, k]; c = lambda v: f'<td class="{cl(v)}">{sg(v,0 if abs(v) >= 100 else 1)}</td>'
        (ld, _), lp, _ = r["low"]; lt = f'<td><b class="dn">{sg(lp)}</b><small>{ld[2:4]}.{int(ld[5:7])}.{int(ld[8:])}</small></td>'
        o += f"<tr><td>{nm}</td>" + (c(r["h"][3]) + c(r["h"][6]) + c(r["h"][12]) if n != "3" else c(r["h"][3]) + c(r["now"])) + lt + "</tr>"
    return o + "</table>"
def card(n, when, name, pill, rows): return f'<div class="sc q{n}" data-s="{n}" tabindex="0"><h3><i>{n}</i>{name}<span class="st">{pill}</span></h3><p class="wh">{when}</p><dl>' + "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in rows) + f"</dl>{cells(n)}</div>"
h, s = PX["h"][-1][1], PX["s"][-1][1]; r1, r2, r3 = R["1", "h"], R["2", "h"], R["3", "h"]
cards = card("1", "2021년 8월 11일 · 숀 킴", "“메모리, 겨울이 온다”", "늦게 왔다", [
    ("이유", "D램 값이 꺾이고 2022년부터 공급이 남아돈다"), ("목표가", "SK하이닉스 15.6만 → <b>8만원</b>, 삼성전자 9.8만 → 8.9만원"),
    ("그 뒤", f"SK하이닉스는 여섯 달 뒤 오히려 <b class='up'>{sg(r1['h'][6],0)}</b>였어요. 겨울은 2022년 여름에야 왔고, 목표가 8만원에는 <b>1년 4개월 뒤</b>(2022년 12월 7일) 닿았어요.")]) + \
  card("2", "2024년 9월 15일 · 숀 킴", "“겨울이 다가온다”", "옆집에 왔다", [
    ("이유", "재고가 쌓이고, 2025년부터 값이 내리고, HBM 성장도 둔해진다"), ("목표가", "SK하이닉스 26만 → <b>12만원</b>(비중축소), 삼성전자 10.5만 → 7.6만원"),
    ("그 뒤", f"SK하이닉스는 12만원 근처에도 안 갔고 1년 뒤 <b class='up'>{sg(r2['h'][12],0)}</b>였어요. 정작 빠진 건 비중확대로 남겨 둔 삼성전자였어요. 두 달 만에 <b class='dn'>{sg(R['2','s']['low'][1])}</b>.")]) + \
  card("3", "2026년 7월 6일 · 투자전략 보고서", "반도체 비중을 줄여라", "바로 왔다", [
    ("이유", "빅테크가 AI 투자를 줄이면 반도체 이익 눈높이도 내려간다"), ("목표가", "기사에는 목표가를 바꿨다는 내용도, ‘겨울’이라는 말도 없어요."),
    ("그 뒤", f"다음 날 SK하이닉스가 6.1% 빠졌고, 지금까지 <b class='dn'>{sg(r3['now'],0)}</b>예요. 세 번 중 가장 빨리, 가장 크게 왔어요.")])
# 홈 줄 그래프
v = [math.log(x[1]) for i, x in enumerate(PX["h"]) if x[0] >= "2021-07-01" and (i % 10 == 0 or i == len(PX["h"]) - 1)]; dd = [x[0] for i, x in enumerate(PX["h"]) if x[0] >= "2021-07-01" and (i % 10 == 0 or i == len(PX["h"]) - 1)]
sx = lambda i: round(i / (len(v) - 1) * 104, 1); sy = lambda q: round(4 + (max(v) - q) / (max(v) - min(v)) * 26, 1); sp = "M" + " L".join(f"{sx(i)},{sy(q)}" for i, q in enumerate(v))
hs = f'<svg viewBox="0 0 104 34"><path class="ar" d="{sp} L104,34 L0,34Z"/><path class="ln" d="{sp}"/>' + "".join((lambda i: f'<circle cx="{sx(i)}" cy="{sy(v[i])}" r="3.6" fill="{COL[n]}"/>')(max(j for j, x in enumerate(dd) if x <= d or j == 0)) for n, d, _ in CALL) + "</svg>"
js = {k: {n: [round((PX[k][at(k, d) + j][1] / PX[k][at(k, d)][1] - 1) * 100, 1) for j in range(0, min(W, len(PX[k]) - 1 - at(k, d)) + 1)] for n, d, _ in CALL} for k in ST}
tgap = lambda t, p: f"{abs((p/t-1)*100):.0f}%"
css = """
:root{--soft:#F9FAFB;--hair:#E5E7EB;--ink:#13151A;--muted:#5B6472;--up:#E03131;--dn:#2775ED}
*{box-sizing:border-box}body{margin:0;background:var(--soft);font-family:'Pretendard Variable',Pretendard,-apple-system,sans-serif;color:var(--ink);word-break:keep-all;-webkit-font-smoothing:antialiased}i,em,s{font-style:normal;text-decoration:none}[hidden]{display:none!important}
.wrap{max-width:880px;margin:0 auto;padding:20px 16px 60px}.lab{font-size:12px;font-weight:700;color:#fff;background:var(--ink);display:inline-block;padding:4px 10px;border-radius:6px;margin:28px 0 10px}.lab:first-child{margin-top:0}
.card{background:#fff;border:1px solid var(--hair);border-radius:14px;padding:16px;margin-top:12px}.bk{padding:0;overflow:hidden}.bh{padding:14px 16px 2px;font-size:15px;font-weight:800}.bh span{border-left:3px solid #006EFF;padding-left:8px}.bs{font-size:13px;color:var(--muted);padding:2px 16px 11px;margin:0}
.hr{display:grid;grid-template-columns:1fr 104px 14px;gap:12px;align-items:center;padding:12px 16px;border-top:1px solid var(--hair);color:inherit;text-decoration:none}.hr .k{display:flex;justify-content:space-between;font-size:12px;font-weight:700;color:var(--muted)}.hr .k em{font-weight:500}.hr .b{font-size:15.5px;font-weight:800;line-height:1.35;margin-top:3px}.hr .ds{font-size:12px;color:#334155;margin-top:2px;line-height:1.45}.hr .go{color:#94A3B8;font-weight:700}.old{opacity:.5}.hr svg{width:100%;height:34px;overflow:visible;display:block}.ar{fill:#0F172A;opacity:.06}.ln{fill:none;stroke:#334155;stroke-width:1.4;stroke-linejoin:round}.hr circle{stroke:#fff;stroke-width:1.4}
.cr,.eye{font-size:12.5px;color:var(--muted);margin:0 0 8px}h1{font-size:25px;line-height:1.38;margin:0 0 6px;letter-spacing:-.02em}.lead{font-size:14.5px;line-height:1.7;color:#334155;margin:0 0 14px}
.kp{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.kp div{background:#fff;border:1px solid var(--hair);border-radius:10px;padding:10px 12px;border-top:3px solid var(--c)}.kp span,.kp em{display:block;font-size:12px;color:var(--muted);line-height:1.4}.kp b{display:block;font-size:20px;font-weight:800}
h2{font-size:15.5px;margin:0 0 8px;border-left:3px solid #006EFF;padding-left:8px}.sub{font-size:13.5px;line-height:1.65;color:var(--muted);margin:0 0 12px}.sub b{color:var(--ink)}.hd{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}.hd h2{margin:0}
.tb{display:flex;background:#EEF1F5;border-radius:8px;padding:3px}.tb button{border:0;background:none;font:700 12.5px inherit;font-family:inherit;color:var(--muted);padding:5px 12px;border-radius:6px;cursor:pointer}.tb .on{background:#fff;color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.1)}
.q1{--c:#475569}.q2{--c:#B7791F}.q3{--c:#7C3AED}.up{color:var(--up)}.dn{color:var(--dn)}
.wr{margin:6px 6px 0 44px}.ov,.ch{position:relative;height:310px;cursor:crosshair;touch-action:pan-y}.ch{height:290px}.ov svg,.ch svg{position:absolute;inset:0;width:100%;height:100%}path{vector-effect:non-scaling-stroke}.ov path{fill:none;stroke:var(--c);stroke-width:2.2;stroke-linejoin:round;transition:opacity .15s}.px{fill:none;stroke:var(--ink);stroke-width:1.7;stroke-linejoin:round}
.g{position:absolute;left:0;right:0;border-top:1px solid #EEF1F5}.g.z{border-color:#94A3B8}.g s{position:absolute;right:100%;top:-8px;margin-right:6px;font-size:12px;line-height:16px;color:#64748B;white-space:nowrap}
.d{position:absolute;width:10px;height:10px;border-radius:50%;background:var(--c,#13151A);border:2px solid #fff;transform:translate(-50%,-50%);pointer-events:none;transition:opacity .15s}.d.lo{background:#fff;border-color:var(--c)}.t{background:rgba(255,255,255,.85);border-radius:4px;padding:0 3px;position:absolute;font-size:12px;font-weight:700;color:var(--c);transform:translate(-50%,9px);white-space:nowrap;pointer-events:none;transition:opacity .15s}
.el{position:absolute;border:0;background:rgba(255,255,255,.82);border-radius:4px;padding:1px 3px;font-family:inherit;font-size:12px;font-weight:600;color:var(--c);cursor:pointer;white-space:nowrap;transition:opacity .15s}.el b{font-weight:800}
.ov[data-on="1"] :is(.q2,.q3),.ov[data-on="2"] :is(.q1,.q3),.ov[data-on="3"] :is(.q1,.q2){opacity:.15}.cx{position:absolute;top:0;bottom:0;border-left:1px solid #64748B;opacity:0;pointer-events:none}
.ax{position:relative;height:24px}.ax em{position:absolute;font-size:12px;color:#64748B;padding-top:6px;transform:translateX(-50%);white-space:nowrap}.ax.l em:first-child{transform:none}
.sc{border:1px solid var(--hair);border-radius:12px;padding:15px 16px;margin-top:10px;cursor:pointer;transition:box-shadow .15s,border-color .15s}.sc.on{border-color:var(--c);box-shadow:0 0 0 1px var(--c)}.sc h3{display:flex;align-items:center;gap:8px;font-size:16.5px;margin:0}.sc h3 i{flex:none;width:22px;height:22px;border-radius:50%;background:var(--c);color:#fff;font-size:12.5px;display:inline-flex;align-items:center;justify-content:center}.st{margin-left:auto;font-size:12px;font-weight:800;color:#fff;background:var(--c);border-radius:999px;padding:4px 11px;white-space:nowrap}.wh{font-size:12.5px;color:var(--muted);margin:4px 0 9px 30px}
.sc dl{display:grid;grid-template-columns:46px 1fr;gap:6px 10px;margin:0;font-size:13.5px;line-height:1.6}.sc dt{font-size:12.5px;color:var(--muted);padding-top:1px}.sc dd{margin:0;color:#334155}.sc dd b:not(.up):not(.dn){color:var(--ink)}
.rt{width:100%;border-collapse:collapse;margin-top:11px;font-variant-numeric:tabular-nums;background:var(--soft);border-radius:8px}.rt th,.rt td{font-size:13px;text-align:right;padding:6px 9px}.rt th{font-size:12px;font-weight:600;color:var(--muted)}.rt td{font-weight:700;border-top:1px solid var(--hair)}.rt td:first-child{text-align:left;font-weight:600}.rt small{display:block;font-size:12px;font-weight:500;color:var(--muted)}
.lg{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12.5px;color:var(--muted);margin-bottom:8px}.lg span{display:inline-flex;align-items:center;gap:5px}.lg i{display:inline-block}.lg .p{width:16px;border-top:2px solid var(--ink)}.lg .c{width:10px;height:10px;border-radius:50%}
.stm{position:absolute;width:0;border-left:2px solid;transform:translateX(-1px);opacity:.45}.stm.up{border-color:#E86464}.stm.dn{border-color:#5D97F1}.tp{position:absolute;width:13px;height:13px;border-radius:50%;border:2px solid #fff;transform:translate(-50%,-50%);cursor:pointer;outline:none}.tp.up{background:#E86464}.tp.dn{background:#5D97F1}.tp.k{background:#94A3B8}.tp:hover,.tp:focus{box-shadow:0 0 0 3px rgba(19,21,26,.18)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}.two>div{background:var(--soft);border-radius:10px;padding:13px 14px;font-size:13.5px;line-height:1.65;color:#334155;border-top:3px solid var(--c)}.two h4{margin:0 0 6px;font-size:14.5px;color:var(--ink)}.two p{margin:0 0 7px}.two .big{font-size:21px;font-weight:800;margin:0}.two small{font-size:12.5px;color:var(--muted)}
.nt{font-size:12.5px;color:var(--muted);line-height:1.6;margin:12px 0 0}.qt{border-left:3px solid #B7791F;background:#FFFBEB;border-radius:0 10px 10px 0;padding:11px 14px;font-size:14px;line-height:1.6;margin-top:12px}
.br{display:grid;grid-template-columns:84px 1fr;gap:10px;align-items:center;font-size:13px;margin-top:9px}.br b{font-size:13.5px}.bar{position:relative;height:26px;background:#EEF1F5;border-radius:6px}.bar i{position:absolute;left:0;top:0;bottom:0;background:#CBD5E1;border-radius:6px 0 0 6px}.bar span{position:absolute;top:4px;font-size:12px;font-weight:700;padding:0 8px;white-space:nowrap}.bar .tt{right:0;color:var(--muted)}
.warn{background:#FEF3C7;border-radius:10px;padding:12px 14px 12px 30px;margin:0;font-size:13px;line-height:1.7;color:#5B4A1F}details{margin-top:14px;font-size:12.5px;color:var(--muted);line-height:1.7}summary{font-weight:700;cursor:pointer}details a{color:var(--muted)}
#tp{position:fixed;z-index:9;background:#13151A;color:#fff;border-radius:10px;padding:9px 11px;font-size:12.5px;line-height:1.55;pointer-events:none;display:none;max-width:260px;box-shadow:0 6px 18px rgba(0,0,0,.18)}
@media(max-width:560px){.hr{grid-template-columns:1fr 84px 12px;gap:10px}.hr .k{display:block}.hr .k em{display:block}h1{font-size:21px}.kp div{padding:9px}.kp b{font-size:17px}.card{padding:15px 13px}.bk{padding:0}.wr{margin-left:40px;margin-right:2px}.ov{height:290px}.two{grid-template-columns:1fr}.sc{padding:14px 12px}.sc h3{font-size:15.5px}.sc dl{grid-template-columns:40px 1fr}.rt th,.rt td{padding:6px 5px;font-size:12.5px}.wh{margin-left:0}.ax.l em:nth-child(2){display:none}}
"""
html = f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>시안 · 모건스탠리 반도체 겨울</title><link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/variable/pretendardvariable.css"><style>{css}</style></head><body><div class="wrap">
<span class="lab">① 종목 홈: ‘시장 전망’에 한 줄 추가 (‘다음 차례’ 줄 자리)</span>
<div class="card bk"><div class="bh"><span>🧭 시장 전망</span></div><p class="bs">앞으로의 시장을 두고 나온 말들을, 매일 실제 지수와 나란히 놓고 점검해요.</p>
<div class="hr old"><div><div class="k">산타랠리와 7,428 · 1분기 S&amp;P 500</div><div class="b">산타는 1분기를 모른다, 볼 선은 7,428</div></div><span></span><span class="go">›</span></div>
<a class="hr" href="#pg"><div><div class="k">모건스탠리 · 반도체 경고 세 번<em>12/23(수) 종가</em></div><div class="b">첫 겨울은 늦게 왔고, 두 번째는 옆집에 왔다</div><div class="ds">올해 7월 경고 뒤 SK하이닉스 <b class="dn">{sg(r3["now"],0)}</b> · 지금 목표가 160만원, 주가 {won(h)}원</div></div>{hs}<span class="go">›</span></a></div>
<span class="lab" id="pg">② 새 글: /views/ms-memory-winter/ (가칭)</span>
<p class="cr">종목 홈 › 시장 전망 › 모건스탠리 반도체 겨울</p><p class="eye">SK하이닉스 · 삼성전자 · 매일 정규장 종가로 갱신 · 지금은 12/23(수) 종가</p>
<h1>첫 겨울은 늦게 왔고<br>두 번째 겨울은 옆집에 왔다</h1>
<p class="lead">모건스탠리는 ‘반도체 저승사자’로 불려요. 2021년과 2024년에 메모리의 겨울을 예고했고, 올여름엔 비중을 줄이라고 했어요. 세 번의 경고 뒤 두 회사 주가가 실제로 어떻게 움직였는지 맞춰 봤어요.</p>
<div class="kp"><div class="q1"><span>2021년 경고</span><b class="dn">{sg(r1["low"][1],0)}</b><em>SK하이닉스 바닥, 16개월 뒤</em></div><div class="q2"><span>2024년 경고</span><b class="up">{sg(r2["h"][12],0)}</b><em>SK하이닉스 1년 뒤</em></div><div class="q3"><span>올해 7월 경고</span><b class="dn">{sg(r3["now"],0)}</b><em>SK하이닉스 지금까지</em></div></div>
<div class="card"><div class="hd"><h2>경고한 날을 0으로 맞추면</h2><div class="tb"><button class="on" data-t2="h">SK하이닉스</button><button data-t2="s">삼성전자</button></div></div>
<p class="sub">같은 회사가 같은 경고를 했는데 길이 전부 달랐어요. 선 색과 번호는 아래 카드와 같고, 카드를 누르면 그 선만 또렷해져요.</p>
<div class="wr">{ov("h")}{ov("s")}<div class="ax l">{xax}</div></div>
{cards}<p class="nt">기준은 보고서가 나온 날(쉬는 날이면 직전 거래일) 종가예요. 2021년은 보고서가 나온 당일 이미 SK하이닉스가 6.2% 빠진 뒤의 값이에요.</p></div>
<div class="card"><h2>왜 한 번은 맞고 한 번은 빗나갔나</h2><p class="sub">두 번 모두 ‘메모리 값이 내린다’가 근거였어요. 갈린 건 그 뒤 실적이었어요.</p>
<div class="two"><div class="q1"><h4>2021년: 진짜 공급이 넘쳤다</h4><p class="big dn">−7조 7,303억원</p><small>SK하이닉스 2023년 영업손실</small><p style="margin-top:8px">세계 D램 매출은 2021년 4분기 −5.8%로 꺾이기 시작해, 2022년 4분기엔 한 분기 만에 −32.5%가 됐어요.</p></div><div class="q2"><h4>2024년: AI가 겨울을 덮었다</h4><p class="big up">+23조 4,673억원</p><small>SK하이닉스 2024년 영업이익(당시 사상 최대)</small><p style="margin-top:8px">HBM 같은 AI용 메모리가 실적을 끌어올렸어요.</p></div></div>
<div class="qt"><b>한 달 만에 나온 반성문.</b> 2024년 10월 말 모건스탠리는 SK하이닉스 전망이 <b>“단기적으로 틀렸다”</b>고 인정했어요. 그런데 보고서 제목은 ‘겨울은 항상 마지막에 웃는다’였고, 목표가는 12만원에서 13만원으로만 올렸어요.</div></div>
<div class="card"><div class="hd"><h2>목표가는 주가를 따라갔다</h2><div class="tb"><button class="on" data-t2="h">SK하이닉스</button><button data-t2="s">삼성전자</button></div></div>
<p class="sub">점은 모건스탠리가 새로 낸 목표가, 세로 막대는 바꾸기 전에서 얼마나 옮겼는지예요. 2024년에 12만원을 부른 SK하이닉스를 2년도 안 돼 <b>260만원</b>으로 불렀어요.</p>
<div class="lg"><span><i class="p"></i>주가</span><span><i class="c" style="background:#E86464"></i>목표가 올림</span><span><i class="c" style="background:#5D97F1"></i>목표가 내림</span><span><i class="c" style="background:#94A3B8"></i>그때 목표가(바꾸기 전 값 미확인)</span></div>
{tg("h")}{tg("s")}<p class="nt">세로축은 같은 간격이 같은 비율이에요(로그). 기사로 숫자를 확인한 것만 찍었어요. 사이에 바뀐 목표가가 더 있어요.</p></div>
<div class="card"><h2>지금은 어디쯤인가</h2><p class="sub">2026년 11월 9일, 숀 킴은 목표가를 크게 내리면서도 의견은 ‘비중확대’로 뒀어요. 2028년부터 이익이 절벽처럼 꺾일 수 있다는 이유였어요. 주가는 이미 <b>내린 목표가보다도 아래</b>에 있어요.</p>
<div class="br"><b>SK하이닉스</b><div class="bar"><i style="width:{h/1.6e6*100:.0f}%"></i><span>{won(h)}원</span><span class="tt">목표가 160만원</span></div></div><div class="br"><b>삼성전자</b><div class="bar"><i style="width:{s/309000*100:.0f}%"></i><span>{won(s)}원</span><span class="tt">목표가 30.9만원</span></div></div>
<p class="nt">지금 주가는 목표가보다 SK하이닉스 {tgap(1.6e6,h)}, 삼성전자 {tgap(309000,s)} 아래예요. 겨울을 외치던 곳의 목표가가 주가 위에 있는 건 바닥이라는 뜻이 아니라, 주가가 목표가보다 더 빨리 내려왔다는 뜻이에요.</p></div>
<div class="card"><h2>읽을 때 주의할 점</h2><ul class="warn"><li>경고는 세 번뿐이라 ‘몇 번 맞았다’로 실력을 말하기엔 적어요.</li><li>같은 하락에도 다른 이유가 섞여 있어요. 첫 경고 뒤 코스피도 2022년 9월까지 33% 빠졌고, 올해 7월 뒤로는 코스피도 {abs((P["KOSPI"][-1][1]/8051.33-1)*100):.0f}% 내렸어요.</li><li>세 번째 경고는 메모리 담당 보고서가 아니라 투자전략 쪽 글로 보이고, 기사에 쓴 사람이 나오지 않아요. 8월 6일엔 반대로 ‘다시 살 만하다’고 했고, 그 뒤 SK하이닉스는 {sg((h/PX["h"][at("h","2026-08-06")][1]-1)*100,0)}예요.</li><li>과거 기록이지 예측이 아니고, 매매 권유도 아니에요.</li></ul>
<details><summary>어떻게 계산했나요</summary>정규장 종가(원), 배당 제외. 3개월·6개월·1년은 달력으로 같은 날(쉬는 날이면 직전 거래일)이고, 바닥은 2년 안에서 가장 낮은 종가예요.</details>
<details><summary>출처</summary><a href="https://www.asiae.co.kr/en/article/2021081210044459332">아시아경제 2021.8.12</a> · <a href="https://finance.technews.tw/2021/08/13/analysts-worry-that-the-memory-industry-is-about-to-usher-in-winter/">테크뉴스 2021.8.13</a> · <a href="https://v.daum.net/v/20240919120010001">코리아중앙데일리 2024.9.19</a> · <a href="https://news.mtn.co.kr/news-detail/2024092414163353183">MTN 2024.9.24</a> · <a href="https://m.ekn.kr/view.php?key=20241025029061050">에너지경제 2024.10.25</a> · <a href="https://www.heraldk.com/article/2025092117482617722">헤럴드경제 2025.9.21</a> · <a href="https://biz.sbs.co.kr/amp/article/20000271500">SBS Biz 2025.11</a> · <a href="https://www.hankyung.com/article/2026020290081">한국경제 2026.2.2</a> · <a href="https://www.heraldk.com/article/2026070700025408618">헤럴드경제 2026.7.7</a> · <a href="https://finance.biggo.com/news/e44f86b7-3781-4ed6-b15b-5ab16989319d">BigGo 2026.8</a> · <a href="https://www.segye.com/newsView/20261110510154">세계일보 2026.11.10</a> · <a href="https://www.trendforce.com/presscenter/news/20230302-11588.html">트렌드포스 2023.3.2</a> · <a href="https://www.trendforce.com/news/2022/02/17/overall-dram-output-decreased-nearly-6-qoq-in-4q21-due-to-decline-in-shipments-and-pricing-says-trendforce/">트렌드포스 2022.2.17</a> · <a href="https://mobile.newsis.com/view/NISX20250123_0003042976">뉴시스 2025.1.23</a></details></div>
</div><div id="tp"></div><script>var D={json.dumps(js,separators=(",",":"))},W={W},pin='',$=function(q){{return [].slice.call(document.querySelectorAll(q))}},tp=document.getElementById('tp');
function sh(h,x,y){{tp.innerHTML=h;tp.style.display='block';var w=tp.offsetWidth,e=tp.offsetHeight;tp.style.left=Math.min(Math.max(8,x-w/2),innerWidth-w-8)+'px';tp.style.top=(y-e-14<8?y+18:y-e-14)+'px'}}
function hd(){{tp.style.display='none';$('.cx').forEach(function(c){{c.style.opacity=0}})}}
function on(n){{$('.ov').forEach(function(o){{n?o.dataset.on=n:o.removeAttribute('data-on')}});$('.sc').forEach(function(c){{c.classList.toggle('on',c.dataset.s===n)}})}}
$('[data-t2]').forEach(function(b){{b.onclick=function(){{var k=b.dataset.t2;$('[data-t2]').forEach(function(x){{x.classList.toggle('on',x.dataset.t2===k)}});$('[data-k]').forEach(function(x){{x.hidden=x.dataset.k!==k}})}}}});
$('[data-s]').forEach(function(e){{e.addEventListener('pointerenter',function(v){{if(v.pointerType==='mouse')on(e.dataset.s)}});e.addEventListener('pointerleave',function(v){{if(v.pointerType==='mouse')on(pin)}});e.addEventListener('click',function(){{pin=pin===e.dataset.s?'':e.dataset.s;on(pin);var o=$('.ov').filter(function(x){{return !x.hidden}})[0],t=o.getBoundingClientRect();if(pin&&(t.top<0||t.bottom>innerHeight))o.scrollIntoView({{block:'start',behavior:'smooth'}})}})}});
$('.ov').forEach(function(o){{o.addEventListener('pointermove',function(e){{var r=o.getBoundingClientRect(),j=Math.max(0,Math.min(W,Math.round((e.clientX-r.left)/r.width*W))),q=D[o.dataset.k],h='<b>경고 뒤 '+j+'거래일</b>';['1','2','3'].forEach(function(n,i){{var v=q[n][j];if(v!=null)h+='<br>'+['2021년','2024년','2026년'][i]+' '+(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1)+'%'}});var c=o.querySelector('.cx');c.style.left=j/W*100+'%';c.style.opacity=1;sh(h,e.clientX,e.clientY)}});o.addEventListener('pointerleave',hd)}});
$('[data-t]').forEach(function(e){{var f=function(){{var r=e.getBoundingClientRect(),a=e.dataset.t.split('|');sh('<b>'+a[0]+'</b><br>'+a[1]+'<br>'+a[2],r.left+6,r.top)}};['pointerenter','focus','click'].forEach(function(t){{e.addEventListener(t,f)}});['pointerleave','blur'].forEach(function(t){{e.addEventListener(t,hd)}})}});addEventListener('scroll',hd,{{passive:true}});</script></body></html>'''
(HERE.parents[1] / "prototypes" / "2026-12-24-ms-winter.html").write_text(html, encoding="utf-8")
