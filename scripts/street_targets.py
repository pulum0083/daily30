# 월가 하우스별 S&P 500 연말 목표치와 지난 예상의 성적을 모은 페이지(/views/wall-street-2027/)를 만든다
"""거장들의 시장 전망 두 번째 페이지(2026-12-22, 시안 docs/prototypes/2026-12-22-wallst-2027.html).

목표치·발표일·근거·해마다 예상 평균은 scripts/config/street_targets.json에 손으로 적고(출처 필수),
지금 지수·해마다 실제 종가·등락·개수·가운데값은 전부 여기서 야후 일봉으로 계산한다(§0).
마지막 일봉이 직전 미국장이 아니면 쓰지 않는다 — 직전 파일·페이지가 남는다(§14·§20).

'오른다'는 목표치가 기준 지수보다 높다는 뜻이다. 기준 지수는 직전 해 마지막 종가이고, 그 해가 아직 안 끝났으면
지금 종가다. 직전 해가 끝나면 그 해가 자동으로 지난 기록에 들어간다(17번 → 18번).
investor_views.py가 부른다 — 홈 블록 파일(views-home.json)의 주인은 하나다.
"""
import json
import statistics
import sys
from collections import Counter
from datetime import date, datetime

import investor_views as iv
from investor_views import KST, ROOT, md, mdw, pct, sg

CONFIG = ROOT / "scripts" / "config" / "street_targets.json"
NEAR = 5                                   # '맞힌 해' = 실제 종가가 예상과 5% 안
FLAT = 0.05                                # 0.0%로 보이는 등락은 제자리(2011년 −0.003%)


def load():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def n0(v):
    return f"{v:,.0f}"


# ---------------------------------------------------------------- 수집

def build(conf, rows):
    """rows = [(날짜, 종가)] — 해마다 마지막 종가와 직전 해(conf.last_year) 일별 종가."""
    years = {h["year"] for h in conf["history"]} | {h["year"] - 1 for h in conf["history"]}
    closes = {}
    for d, c in rows:
        if int(d[:4]) in years:
            closes[d[:4]] = round(c, 2)
    ly = conf["last_year"]["year"]
    start = max(d for d, _ in rows if int(d[:4]) == ly - 1)
    daily = [[d, round(c, 2)] for d, c in rows if start <= d and int(d[:4]) <= ly]
    return {"id": conf["id"], "asof": rows[-1][0], "close": round(rows[-1][1], 2), "closes": closes, "daily": daily,
            "collected": datetime.now(KST).isoformat(timespec="minutes")}


def collect(conf, today: date):
    import midterm_compare as mc
    from session_label import prev_us_session
    rows = [(d, c) for d, _, _, c in mc.fetch_daily(conf["symbol"])]
    want = prev_us_session(today)
    if not rows or not want or rows[-1][0] != want.isoformat():
        print(f"[street] 마지막 종가 {rows[-1][0] if rows else None} ≠ 직전 미국장 {want}, 쓰지 않는다", file=sys.stderr)
        return None
    return build(conf, rows)


# ---------------------------------------------------------------- 계산

def history(conf, data):
    """해마다 예상·실제. done=False는 아직 안 끝난 해(지금 종가까지)."""
    out = []
    for h in conf["history"]:
        prev, close = data["closes"][str(h["year"] - 1)], data["closes"].get(str(h["year"]))
        if close is None:
            continue
        done = int(data["asof"][:4]) > h["year"]
        out.append({**h, "done": done, "close": close, "exp": pct(h["target"], prev), "act": pct(close, prev),
                    "miss": pct(close, h["target"])})
    return out


def summary(conf, data):
    hist = [h for h in history(conf, data) if h["done"]]
    prev = str(conf["year"] - 1)
    ended = int(data["asof"][:4]) >= conf["year"]
    base = data["closes"][prev] if ended else data["close"]
    t = [f["target"] for f in conf["firms"]]
    return {"n": len(t), "up": sum(v > base for v in t), "base": base, "ended": ended,
            "median": statistics.median(t), "lo": min(t), "hi": max(t),
            "hn": len(hist), "said_up": sum(h["exp"] > 0 for h in hist),
            "fell": [h["year"] for h in hist if h["act"] < -FLAT],
            "near": [h["year"] for h in hist if abs(h["miss"]) <= NEAR],
            "above": sum(h["miss"] > 0 for h in hist),
            "miss": statistics.median(abs(h["miss"]) for h in hist)}


def headline(conf, s):
    a = f"월가 {s['n']}곳 " + ("모두" if s["up"] == s["n"] else f"중 {s['up']}곳이") + f" “{conf['year']}년도 오른다”"
    b = (f"지난 {s['hn']}번도 전부 그렇게 말했다" if s["said_up"] == s["hn"] else
         f"지난 {s['hn']}번 중 {s['said_up']}번도 그렇게 말했다")
    return a, b


# ---------------------------------------------------------------- 화면

def _rng(r):
    return f"{n0(r[0])}~{n0(r[1])}"


def _josa_year(ys):
    return "·".join(str(y) for y in ys)


def firm_rows(conf, now, base_med):
    lo = min([f["target"] for f in conf["firms"]] + [now])
    hi = max([f["target"] for f in conf["firms"]] + [f.get("was", 0) for f in conf["firms"]] + [now])
    lo, hi = lo - 200, hi + 200
    x = lambda v: round((v - lo) / (hi - lo) * 100, 2)
    rows, put = [], False
    for f in sorted(conf["firms"], key=lambda f: -f["target"]):        # 같은 값은 설정 순서 그대로
        v = f["target"]
        show = _rng(f["range"]) if f.get("range") else n0(v)
        p = pct(v, now)
        was = (_rng(f["was_range"]) if f.get("was_range") else n0(f["was"])) if f.get("was") else None
        rows.append({"name": f["name"], "who": f["who"], "show": show, "wide": bool(f.get("range")), "x": x(v),
                     "cls": "up" if v > now else "dn", "pct": sg(p, 0), "left": min(x(now), x(v)),
                     "w": round(abs(x(v) - x(now)), 2), "ox": x(f["was"]) if was else None,
                     "ol": min(x(f["was"]), x(v)) if was else None, "ow": round(abs(x(f["was"]) - x(v)), 2) if was else None,
                     "med": not put and v < base_med,
                     "tip": [f["name"] + (f" · {f['who']}" if f["who"] else ""), f"목표 {show} · 지금보다 {sg(p)}", f"발표 {f['when']}"]
                            + ([f"바로 앞 목표 {was}"] if was else [])})
        put = put or v < base_med
    ticks = [{"v": n0(v), "x": x(v)} for v in range(int(-(-lo // 1000) * 1000), int(hi) + 1, 1000)]
    return {"rows": rows, "now_x": x(now), "ticks": ticks}


def year_cols(conf, data, s):
    hist = history(conf, data)
    c = conf["consensus"]
    nxt = pct(c["target"], s["base"])
    top = max([h["act"] for h in hist] + [h["exp"] for h in hist] + [nxt]) + 4
    bot = min([h["act"] for h in hist] + [0]) - 4
    y = lambda p: round((top - p) / (top - bot) * 100, 2)
    cols = []
    for h in hist:
        flat = abs(h["act"]) < FLAT
        act = "0.0%(제자리)" if flat else sg(h["act"])
        tip = [f"{h['year']}년" + ("" if h["done"] else " · 진행 중"), f"예상 {sg(h['exp'])} ({n0(h['target'])})",
               (f"실제 {act}" if h["done"] else f"{md(data['asof'])}까지 {act}") + f" ({n0(h['close'])})"]
        if h["done"]:
            tip.append(f"예상보다 {abs(h['miss']):.1f}% {'위' if h['miss'] > 0 else '아래'}에서 끝남")
        a, b = sorted((y(h["act"]), y(0)))
        cols.append({"label": str(h["year"])[2:], "cls": ("flat" if flat else "up" if h["act"] > 0 else "dn") + ("" if h["done"] else " live"),
                     "top": a, "h": round(max(b - a, .6), 2), "exp": y(h["exp"]), "tip": tip})
    cols.append({"label": str(conf["year"])[2:], "cls": "", "top": None, "h": None, "exp": y(nxt), "next": True,
                 "tip": [f"{conf['year']}년 예상", f"{c['name']}({c['n']}명) {n0(c['target'])}",
                         f"{str(conf['year'] - 1) + '년 말' if s['ended'] else '지금'}보다 {sg(nxt)}"]})
    grid = [{"v": ("+" if g > 0 else "−" if g < 0 else "") + f"{abs(g)}%", "y": y(g), "zero": g == 0} for g in range(-45, 46, 15) if bot < g < top]
    return {"cols": cols, "grid": grid}


def last_year_chart(conf, data):
    ly, pts, av = conf["last_year"], data["daily"], conf["last_year"]["avgs"]
    d0, d1 = date.fromisoformat(pts[0][0]), date(ly["year"], 12, 31)
    x = lambda d: round((date.fromisoformat(d) - d0).days / (d1 - d0).days * 100, 2)
    vals = [v for _, v in pts] + [a["v"] for a in av]
    lo, hi = min(vals) - 150, max(vals) + 280
    y = lambda v: round((hi - v) / (hi - lo) * 100, 2)
    avs = [a for a in av if a["d"] <= pts[-1][0]]
    step = f"M{x(avs[0]['d'])},{y(avs[0]['v'])}" + "".join(f" H{x(a['d'])} V{y(a['v'])}" for a in avs[1:]) + f" H{x(pts[-1][0])}"
    line = " ".join(f"{'M' if k == 0 else 'L'}{x(d)},{y(v)}" for k, (d, v) in enumerate(pts))
    top_a = max(avs, key=lambda a: a["v"])
    peak, low, end = max(pts, key=lambda p: p[1]), min(pts, key=lambda p: p[1]), pts[-1]
    done = int(data["asof"][:4]) > ly["year"]
    say = f"지수가 오르자 월가 평균 목표치도 {n0(avs[0]['v'])}에서 {n0(top_a['v'])}까지 올라갔어요."
    if end[1] < peak[1] * .95:
        say += f" 지수는 {md(peak[0])} 최고치에서 꺾였어요."
    return {"title": f"{ly['year']}년은 어땠나" if done else "올해는 어땠나", "say": say, "line": line, "step": step,
            "avgs": [{"x": x(a["d"]), "y": y(a["v"])} for a in avs], "peak": [x(peak[0]), y(peak[1])],
            "labels": [{"x": x(avs[0]["d"]), "y": y(avs[0]["v"]), "t": n0(avs[0]["v"]), "c": "av first"},
                       {"x": x(top_a["d"]), "y": y(top_a["v"]), "t": f"{top_a['t']} {n0(top_a['v'])}", "c": "av"},
                       {"x": x(low[0]), "y": y(low[1]), "t": f"{md(low[0])} {n0(low[1])}", "c": "low"},
                       {"x": x(end[0]), "y": y(end[1]), "t": (md(end[0]) if done else "지금"), "t2": n0(end[1]), "c": "end"}],
            "ends": [[x(low[0]), y(low[1])], [x(end[0]), y(end[1])]],
            "ticks": [{"v": n0(v), "y": y(v)} for v in range(int(-(-lo // 500) * 500), int(hi) + 1, 500)],
            "months": [{"t": f"{m}월", "x": x(f"{ly['year']}-{m:02d}-01")} for m in (1, 4, 7, 10)],
            "js": json.dumps({"d0": d0.isoformat(), "d1": d1.isoformat(), "pts": pts, "avs": [[a["d"], a["v"]] for a in avs]},
                             ensure_ascii=False, separators=(",", ":"))}


def view_cards(conf, now):
    by = {f["name"]: f for f in conf["firms"]}
    below = [f["name"] for f in conf["firms"] if f["target"] < now]
    out = []
    for v in conf["views"]:
        f = by[v["firm"]]
        only = f"{len(conf['firms'])}곳 가운데 유일하게 지금보다 낮아요. " if below == [f["name"]] else ""
        out.append({"target": n0(f["target"]), "name": f["name"], "who": f["who"], "cls": "up" if f["target"] > now else "dn", "text": only + v["text"]})
    return out


def context(conf, data):
    s = summary(conf, data)
    a, b = headline(conf, s)
    now, c = data["close"], conf["consensus"]
    when = f"{conf['year'] - 1}년 말" if s["ended"] else "지금"
    hist = [h for h in history(conf, data) if h["done"]]
    kpis = [(f"{s['n']}곳 가운데값", n0(s["median"]), f"지금보다 {sg(pct(s['median'], now), 0)}"),
            ("가장 낮은 곳~높은 곳", f"{n0(s['lo'])}~{n0(s['hi'])}", f"{n0(s['hi'] - s['lo'])}포인트 차이"),
            (f"지난 {s['hn']}번 오차", f"보통 {s['miss']:.0f}%", "위든 아래든")]
    takes = [(f"{s['hn']}번 중 {s['said_up']}번", "평균 예상이 “오른다”"),
             (f"{len(s['fell'])}번", f"실제로는 내린 해 ({_josa_year(s['fell'])})"),
             (f"{len(s['near'])}번", f"{NEAR}% 안으로 맞힌 해 ({_josa_year(s['near'])})"),
             (f"{s['above']}번", "예상보다 더 높이 끝난 해")]
    table = [{"y": h["year"], "exp": f"{n0(h['target'])} ({sg(h['exp'])})", "act": f"{n0(h['close'])} ({'0.0%' if abs(h['act']) < FLAT else sg(h['act'])})",
              "miss": sg(h["miss"]), "survey": h["survey"], "url": h["url"], "checked": h["checked"]} for h in reversed(hist)]
    srcs, seen = [], set()
    for x in [{"name": f"{f['name']} · {f['source']['name']}", "url": f["source"]["url"]} for f in conf["firms"]] + \
            conf["last_year"]["sources"] + conf["eps"]["sources"] + conf["extra_sources"]:
        if x["name"] not in seen:
            seen.add(x["name"])
            srcs.append(x)
    e = conf["eps"]
    return {"c": conf, "d": data, "s": s, "title1": a, "title2": b, "kpis": kpis, "takes": takes, "now": n0(now),
            "now_full": f"{now:,.2f}", "asof_label": mdw(data["asof"]), "firms": firm_rows(conf, now, s["median"]),
            "median": n0(s["median"]), "years": year_cols(conf, data, s), "ly": last_year_chart(conf, data),
            "consensus_line": f"{conf['year']}년 칸의 점선은 {c['name']}({c['when']}, {c['n']}명) {n0(c['target'])}이고 {when}보다 {sg(pct(c['target'], s['base']))}예요.",
            "eps_gap": f"{(e['hi'] / e['lo'] - 1) * 100:.0f}%", "views": view_cards(conf, now), "table": table,
            "unchecked": _josa_year(h["year"] for h in hist if not h["checked"]), "sources": srcs, "url": f"/views/{conf['id']}/"}


def home_row(conf, data):
    s = summary(conf, data)
    bins = Counter(int(f["target"] // 200) for f in conf["firms"])
    lo, hi = min(bins), max(bins)
    title = headline(conf, s)[0].replace(f"월가 {s['n']}곳", f"{s['n']}곳", 1)
    return {"type": "street", "id": conf["id"], "url": f"/views/{conf['id']}/", "k": f"월가 {s['n']}곳 · {conf['year']}년 {conf['index_name']} 목표치",
            "title": title, "median": s["median"], "since": pct(s["median"], data["close"]), "past": s["hn"], "past_up": s["said_up"],
            "now": round(data["close"] / 200 - lo, 2), "bins": [bins.get(k, 0) for k in range(lo, hi + 1)]}


def render(conf, data) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = context(conf, data)
    url = f"{SITE_BASE}{ctx['url']}"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("거장들의 시장 전망", "/stocks/"),
                                                    (f"월가 {conf['year']}년 목표치", ctx["url"])]))]})
    out = iv.OUT_DIR / conf["id"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    blocked = gate_write(out, make_env().get_template("pages/street_targets.html").render(**ctx), url)
    if not blocked:
        print(f"[street] 월가 {conf['year']}년 목표치 페이지 → {out}")
    return not blocked


def run(today: date, render_only=False):
    """(새로 썼나, 홈 줄용 (기준일, 줄) 또는 None). 수집에 실패하면 직전 data.json으로 홈 줄만 낸다."""
    conf = load()
    path = iv.OUT_DIR / conf["id"] / "data.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    ok = False
    if render_only:
        ok = bool(data) and render(conf, data)
    else:
        try:
            new = collect(conf, today)
        except Exception as e:
            print(f"[street] 수집 실패 — 직전 파일을 둔다: {e}", file=sys.stderr)
            new = None
        if new:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            data, ok = new, render(conf, new)
    return ok, ((data["asof"], home_row(conf, data)) if data else None)
