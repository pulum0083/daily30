# 산타랠리와 7,428 글(/views/santa-7428/) — 매일 직전 미국장 종가로 세 갈래 중 어디인지 판정하고 페이지를 만든다
"""시장 전망 블록 맨 위 글(2026-12-24, 시안 docs/prototypes/2026-12-24-santa-7428.html).

날짜·선은 scripts/config/santa_7428.json, 과거 기록은 santa_7428_backtest.json, 지금 지수·평균선·판정은 야후 일봉으로
여기서 계산한다(§0, LLM 없음). 마지막 일봉이 직전 미국장이 아니면 쓰지 않는다 — 직전 파일·페이지가 남는다(§14·§20).

판정(종가만 본다. 나중 일이 앞 판정을 덮는다)
  1 계속 상승: 종가가 7,428을 넘으면.
  2 박스권: 산타 구간(12/24~1/5)이 플러스로 끝났는데 아직 못 넘었으면.
  3 다시 하락: 구간이 마이너스로 끝나거나(win), 7,428을 넘었다가 50일 평균 아래로 마감하거나(ma), 두 바닥 아래로 마감하면(low).
  3이 된 뒤에도 다시 7,428을 넘으면 1이다.
점선 세 개는 12/23 종가에서 그린 그대로 두고 검은 선만 매일 이어진다. 3/31 뒤엔 그날 상태로 멈추고, 2주 뒤 홈 줄이 빠진다.
investor_views.py가 부른다 — 홈 블록 파일(views-home.json)의 주인은 하나다.
"""
import json
import sys
from datetime import date, datetime, timedelta

import investor_views as iv
from investor_views import KST, ROOT, md, mdw, pct, sg

CONFIG = ROOT / "scripts" / "config" / "santa_7428.json"
BACKTEST = ROOT / "scripts" / "config" / "santa_7428_backtest.json"
SC = (("1", "계속 상승"), ("2", "박스권"), ("3", "다시 하락"))
TITLES = {None: ("산타는 1분기를 모른다", "볼 선은 7,428이다", "산타는 1분기를 모른다, 볼 선은 7,428"),
          "1": ("7,428을 넘었다", "이제 지키는지 볼 차례다", "7,428을 넘었다, 이제 지키는지 볼 차례"),
          "2": ("산타는 왔는데", "7,428은 못 넘었다", "산타는 왔는데 7,428은 못 넘었다"),
          "win": ("산타는 안 왔다", "그래도 볼 선은 7,428이다", "산타는 안 왔다, 그래도 볼 선은 7,428"),
          "ma": ("7,428을 넘었다가", "다시 내려왔다", "7,428을 넘었다가 다시 내려왔다"),
          "low": ("두 번 버틴 바닥이", "깨졌다", "두 번 버틴 바닥이 깨졌다")}
GAP = 12.5                         # 그래프 오른쪽 이름표 사이 최소 간격(%)


def load():
    return json.loads(CONFIG.read_text(encoding="utf-8")), json.loads(BACKTEST.read_text(encoding="utf-8"))


def n0(v):
    return f"{v:,.0f}"


# ---------------------------------------------------------------- 수집·판정

def build(conf, rows):
    """rows = [(날짜, 종가)] — start부터 end까지 [날짜, 종가, 50일 평균, 200일 평균]."""
    c = [v for _, v in rows]
    hist = [[d, round(v, 2), round(sum(c[k - 49:k + 1]) / 50, 2), round(sum(c[k - 199:k + 1]) / 200, 2)]
            for k, (d, v) in enumerate(rows) if conf["start"] <= d <= conf["end"]]
    return {"id": conf["id"], "asof": hist[-1][0], "hist": hist, "collected": datetime.now(KST).isoformat(timespec="minutes")}


def collect(conf, today: date):
    import midterm_compare as mc
    from session_label import prev_us_session
    rows = [(d, c) for d, _, _, c in mc.fetch_daily(conf["symbol"])]
    want = prev_us_session(today)
    if not rows or not want or rows[-1][0] != want.isoformat():
        print(f"[santa] 마지막 종가 {rows[-1][0] if rows else None} ≠ 직전 미국장 {want}, 쓰지 않는다", file=sys.stderr)
        return None
    return build(conf, rows)


def judge(conf, hist):
    """{st: None|'1'|'2'|'3', why, broke: 처음 넘은 날, win: {k, pct, done}}"""
    base = next(h[1] for h in hist if h[0] == conf["base"])
    low = min(x["close"] for x in conf["lows"])
    st = why = broke = None
    win = {"k": 0, "pct": None, "done": False}
    for d, c, ma50, _ in (h for h in hist if h[0] > conf["base"]):
        if d <= conf["window"][1]:
            win = {"k": win["k"] + 1, "pct": pct(c, base), "done": d == conf["window"][1]}
        if c > conf["level"]:
            st, why, broke = "1", None, broke or d
        elif c < low:
            st, why = "3", "low"
        elif st == "1" and c < ma50:
            st, why = "3", "ma"
        if d == conf["window"][1] and st in (None, "1") and c <= base:
            st, why = "3", "win"
        elif d == conf["window"][1] and st is None:
            st = "2"
    return {"st": st, "why": why, "broke": broke, "win": win}


# ---------------------------------------------------------------- 화면

def calendar(conf, hist):
    """그래프 가로축 거래일 — 지난 날 + 3/31까지 남은 날."""
    out, d, end = [h[0] for h in hist], date.fromisoformat(hist[-1][0]), date.fromisoformat(conf["end"])
    while d < end:
        d += timedelta(days=1)
        if d <= end and d.weekday() < 5 and d.isoformat() not in conf["closed"]:
            out.append(d.isoformat())
    return out


def paths(conf, bt, hist):
    """시나리오별 값 v(k, j, 어느 값) — j는 기준일 뒤 거래일. 7거래일째(1/5)부터 과거 평균 경로다."""
    base = next(h[1] for h in hist if h[0] == conf["base"])
    start = {"1": conf["level"], "2": (base + conf["level"]) / 2, "3": base * (1 + bt["w3"][-1] / 100)}

    def v(k, j, q="avg"):
        if j <= 7:
            return base * (1 + bt["w3"][j] / 100) if k == "3" else base + (start[k] - base) * j / 7
        return start[k] * (1 + bt["g"][k][q][j - 7] / 100)
    return start, v


def chart(conf, bt, data):
    hist = data["hist"]
    days = calendar(conf, hist)
    ix = {d: i for i, d in enumerate(days)}
    b, T = ix[conf["base"]], len(days) - 1
    nf = min(T - b, 7 + bt["days"])                       # 임시 휴장이 생겨 하루 어긋나도 경로 길이를 넘지 않는다
    start, v = paths(conf, bt, hist)
    closes = [h[1] for h in hist]
    lo = min(6700, min(closes) - 100)
    hi = max(8050, max(closes) + 100)
    x = lambda i: round(i / T * 100, 2)
    y = lambda p: round((hi - p) / (hi - lo) * 100, 2)
    knots = [0, 7, *range(12, nf, 5), nf]                 # 선은 5거래일마다 한 점, 툴팁은 매일
    line = lambda pts: "M" + " L".join(f"{a},{c}" for a, c in pts)
    lines, ly = [], []
    for k, name in SC:
        end = v(k, nf)
        ly.append(max(y(end), ly[-1] + GAP) if ly else y(end))
        up = [(x(b + j), y(v(k, j, "q75"))) for j in knots[1:]]
        dn = [(x(b + j), y(v(k, j, "q25"))) for j in reversed(knots[1:])]
        lines.append({"k": k, "name": name, "d": line([(x(b + j), y(v(k, j))) for j in knots]), "band": line(up + dn) + " Z",
                      "x": x(b + nf), "y": y(end), "ly": round(ly[-1], 2), "end": n0(end), "start": n0(start[k]), "avg": sg(bt["g"][k]["avg"][-1])})
    lows = [{"x": x(ix[l["d"]]), "y": y(l["close"])} for l in conf["lows"]]
    w0, w1 = (ix.get(d, 0) for d in conf["window"])
    step = 500
    js = {"d": days, "c": closes, "b": b, "lv": conf["level"], "q": [[round(v(k, j)) for k, _ in SC] for j in range(nf + 1)]}
    return {"line": line([(x(i), y(c)) for i, c in enumerate(closes)]), "lines": lines, "lv": y(conf["level"]),
            "ticks": [{"v": n0(t), "y": y(t)} for t in range(int(-(-lo // step) * step), int(hi) + 1, step)],
            "win": {"x": x(w0), "w": round(x(w1) - x(w0), 2), "c": round((x(w0) + x(w1)) / 2, 2)},
            "lows": lows, "low_x": round(sum(p["x"] for p in lows) / 2, 2), "low_y": max(p["y"] for p in lows),
            "neck": {"x": x(ix[conf["neck"]["d"]]), "y": y(conf["neck"]["high"])},
            "now": {"x": x(len(hist) - 1), "y": y(closes[-1])},
            "months": [{"t": f"{int(d[5:7])}월", "x": x(i)} for i, d in enumerate(days) if i and d[:7] != days[i - 1][:7]],
            "js": json.dumps(js, separators=(",", ":"))}


def ladder(conf, last):
    """지금·200일·50일·목선을 한 줄에. 이름표는 위아래로 번갈아 놓고 같은 쪽끼리 겹치면 옆으로 민다."""
    pts = sorted([(last[1], "지금", "n"), (last[3], "200일선", "g"), (last[2], "50일선", "g"), (conf["level"], "목선", "o")], key=lambda p: p[0])
    a, b = pts[0][0], pts[-1][0]
    pad = max((b - a) * .14, 8)
    x = lambda v: round((v - a + pad) / (b - a + 2 * pad) * 100, 2)
    out = []
    for i, (v, t, c) in enumerate(pts):
        lx = x(v) if i < 2 else max(x(v), out[i - 2]["lx"] + 17)
        out.append({"v": n0(v), "t": t, "c": c, "x": x(v), "lx": round(lx, 2), "up": i % 2 == 1})
    for i in (1, 0):                                      # 밀다가 오른쪽을 넘으면 거꾸로 당긴다
        if out[i + 2]["lx"] > 96:
            out[i + 2]["lx"] = 96
            out[i]["lx"] = min(out[i]["lx"], 79)
    return out


def scatter(bt):
    xa, xb, ya, yb = -4.6, 8, -23, 20
    x = lambda v: round((v - xa) / (xb - xa) * 100, 2)
    y = lambda v: round((yb - v) / (yb - ya) * 100, 2)
    s0 = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v)}%"
    name = {1991, 2008, 2019, 2020, 2024}
    return {"dots": [{"x": x(s), "y": y(a), "c": "u" if a > 0 else "d", "l3": yr >= 2024, "name": yr if yr in name else None,
                      "tip": f"{yr - 1}~{yr}년|산타 구간 {sg(s)}|그 뒤 석 달 {sg(a)}"} for yr, s, a in bt["years"]],
            "x0": x(0), "y0": y(0), "xt": [{"v": s0(v), "x": x(v)} for v in range(-4, 7, 2)], "yt": [{"v": s0(v), "y": y(v)} for v in (10, 0, -10, -20)]}


def bars(bt):
    m = max(abs(p) for _, p in bt["breaks"])
    return [{"t": f"{d[:4]}.{int(d[5:7])}", "v": sg(p), "c": "up" if p > 0 else "dn", "w": round(abs(p) / m * (52 if p > 0 else 42), 1)} for d, p in bt["breaks"]]


def gap_text(conf, now):
    g = pct(conf["level"], now)
    return (f"7,428까지 {g:.1f}% 남음" if g >= .05 else "7,428 바로 아래") if now <= conf["level"] else f"7,428보다 {pct(now, conf['level']):.1f}% 위"


def win_text(conf, j, today):
    w = j["win"]
    if not w["k"]:
        return f"산타 구간 {'오늘 밤' if today.isoformat() == conf['window'][0] else md(conf['window'][0]) + ' 밤'} 시작"
    return f"산타 구간 {sg(w['pct'])}로 끝" if w["done"] else f"산타 구간 {w['k']}일째 {sg(w['pct'])}"


def context(conf, bt, data, today):
    hist, last = data["hist"], data["hist"][-1]
    j, now = judge(conf, hist), last[1]
    st, w = j["st"], j["win"]
    title = TITLES[j["why"] or st]
    prev = hist[-2][1]
    lv = conf["level"]
    over = now > lv
    ended = data["asof"] >= conf["end"]
    kpis = [("3/31 S&P 500" if ended else "지금 S&P 500", n0(now), md(data["asof"]), sg(pct(now, prev)), "up" if now > prev else "dn"),
            ("7,428보다" if over else "7,428까지", sg(pct(now, lv) if over else pct(lv, now), 2), f"{abs(lv - now):,.0f}포인트 {'위' if over else '남음'}", "", ""),
            ("산타 구간", sg(w["pct"]) if w["done"] else f"{w['k']} / 7일",
             "7일 모두 끝남" if w["done"] else (f"지금까지 {sg(w['pct'])}" if w["k"] else win_text(conf, j, today).replace("산타 구간 ", "")), "", "")]
    here = "마지막 자리" if ended else "지금 여기"
    pill = {"1": here if st == "1" else "넘었다가 내려옴" if j["broke"] else f"아직 · {pct(lv, now):.2f}% 남음",
            "2": here if st == "2" else "1/5 종가로 판정" if not w["done"] else "해당 없음",
            "3": here if st == "3" else "1/5 종가부터 판정" if not w["done"] else "해당 없음"}
    say = {"win": f"산타 구간이 {sg(w['pct']) if w['pct'] is not None else ''}로 끝났어요.", "ma": "7,428을 넘었다가 50일 평균 아래로 마감했어요.",
           "low": "종가가 두 바닥(6,893) 아래로 내려갔어요."}
    status = (None if not st else f"<b>지금은 시나리오 {st}이에요.</b> " + (f"{md(j['broke'])} 종가로 7,428을 처음 넘었어요." if st == "1" else
              f"산타 구간은 {sg(w['pct'])}로 끝났지만 7,428은 아직 못 넘었어요." if st == "2" else say[j["why"]]))
    ma50, ma200 = last[2], last[3]
    near = all(0 <= pct(lv, m) <= 1.5 for m in (ma50, ma200))
    return {"c": conf, "bt": bt, "title1": title[0], "title2": title[1], "asof_label": mdw(data["asof"]), "ended": ended, "kpis": kpis,
            "pill": pill, "st": st, "status": status, "chart": chart(conf, bt, data), "ladder": ladder(conf, last), "sp": scatter(bt), "bars": bars(bt),
            "ma_line": "50일·200일 평균도 바로 밑에 모여 있어요." if near else f"지금 50일 평균은 {n0(ma50)}, 200일 평균은 {n0(ma200)}이에요.",
            "avg": {k: sg(g["avg"][-1]) for k, g in bt["g"].items()}, "rate": {k: round(g["up"] / g["n"] * 100) for k, g in bt["g"].items()},
            "santa_avg": f"+{bt['santa']['avg']:.2f}%", "santa_to": n0(next(h[1] for h in hist if h[0] == conf["base"]) * (1 + bt["santa"]["avg"] / 100)),
            "win_done": sg(w["pct"]) if w["done"] else None, "base_close": f"{next(h[1] for h in hist if h[0] == conf['base']):,.2f}",
            "dates": [{**x, "past": x["d"] <= data["asof"]} for x in conf["dates"]], "url": f"/views/{conf['id']}/"}


def home_row(conf, data, today):
    """홈 줄. 3/31에서 2주가 지나면 뺀다."""
    if today > date.fromisoformat(conf["end"]) + timedelta(days=14):
        return None
    j, now = judge(conf, data["hist"]), data["hist"][-1][1]
    return {"type": "line", "id": conf["id"], "url": f"/views/{conf['id']}/", "asof": data["asof"], "k": "산타랠리와 7,428 · 1분기 S&P 500",
            "title": TITLES[j["why"] or j["st"]][2], "now": now, "level": conf["level"],
            "note": f"{gap_text(conf, now)} · {win_text(conf, j, today)}", "spark": [round(h[1]) for h in data["hist"]]}


def render(conf, bt, data, today) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = context(conf, bt, data, today)
    url = f"{SITE_BASE}{ctx['url']}"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("시장 전망", "/stocks/"), ("산타랠리와 7,428", ctx["url"])]))]})
    out = iv.OUT_DIR / conf["id"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    blocked = gate_write(out, make_env().get_template("pages/santa_7428.html").render(**ctx), url)
    if not blocked:
        print(f"[santa] 산타랠리와 7,428 페이지 → {out}")
    return not blocked


def run(today: date, render_only=False):
    """(새로 썼나, 홈 줄용 (기준일, 줄) 또는 None). 수집에 실패하면 직전 data.json으로 홈 줄만 낸다."""
    conf, bt = load()
    path = iv.OUT_DIR / conf["id"] / "data.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    ok = False
    if render_only:
        ok = bool(data) and render(conf, bt, data, today)
    else:
        try:
            new = collect(conf, today)
        except Exception as e:
            print(f"[santa] 수집 실패 — 직전 파일을 둔다: {e}", file=sys.stderr)
            new = None
        if new:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            data, ok = new, render(conf, bt, new, today)
    row = home_row(conf, data, today) if data else None
    return ok, ((data["asof"], row) if row else None)
