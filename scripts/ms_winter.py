# 모건스탠리의 반도체 경고 세 번과 그 뒤 두 회사 주가를 점검하는 글(/views/ms-memory-winter/) — 매일 한국 장 마감 뒤 갱신
"""시장 전망 글(2026-12-24, 시안 docs/prototypes/2026-12-24-ms-winter.html).

경고 날짜·목표가·출처는 scripts/config/ms_winter.json, 2026-12-23까지 주가는 ms_winter_prices.json(바뀌지 않는다),
그 뒤 날은 정규장 공식 종가(kr_official_closes)로 web/views/ms-memory-winter/data.json에 쌓는다. 숫자는 전부 여기서 계산한다(§0, LLM 없음).

기준 = 보고서가 나온 날(쉬는 날이면 직전 거래일) 종가. 3·6·12개월은 달력 같은 날, 바닥은 2년 안 가장 낮은 종가.
두 종목의 마지막 종가가 방금 끝난 정규장 날짜가 아니면 쓰지 않는다 — 직전 파일·페이지가 남는다(§14·§45).
16:25 마감 잡이 --date로 부르고 홈 블록 파일(views-home.json)에서는 자기 줄만 고친다. 아침의 investor_views.py는 home_row만 읽는다.
"""
import argparse
import json
import math
import sys
from calendar import monthrange
from datetime import date, datetime, timedelta

import investor_views as iv
from investor_views import HOME_FILE, KST, ROOT, dlabel, md, mdw, sg

CONFIG = ROOT / "scripts" / "config" / "ms_winter.json"
PRICES = ROOT / "scripts" / "config" / "ms_winter_prices.json"
W = 360                            # 겹쳐 보기 그래프에 그리는 거래일
TOP = 150                          # 그 위는 자른다 — 2024년 뒤 SK하이닉스를 다 그리면 나머지 선이 납작해진다
LIMIT = .31                        # 하루 등락이 가격제한폭을 넘으면 액면분할 등으로 보고 멈춘다
COLORS = {"1": "#475569", "2": "#B7791F", "3": "#7C3AED"}      # 템플릿 .q1~.q3과 같은 색
YSCALE = {"h": ((60000, 3600000), (100000, 300000, 1000000, 3000000)), "s": ((42000, 480000), (50000, 100000, 200000, 400000))}


def load():
    return json.loads(CONFIG.read_text(encoding="utf-8")), json.loads(PRICES.read_text(encoding="utf-8"))


def out_dir(conf):
    return iv.OUT_DIR / conf["id"]


def merged(frozen, data):
    """{h, s, k: [(날짜, 종가)]} — 고정 기록 뒤에 쌓인 날을 붙인다."""
    return {k: [tuple(r) for r in frozen[k]] + [tuple(r) for r in (data or {}).get(k, []) if r[0] > frozen[k][-1][0]] for k in "hsk"}


def won(v):
    return f"{v / 1e4:,.1f}만".replace(".0만", "만")


def cls(v):
    return "up" if v > 0 else "dn" if v < 0 else ""


# ---------------------------------------------------------------- 수집

def append_new(old, frozen, fetched, want):
    """새 날만 더한 기록. 두 종목·코스피가 모두 want 날짜까지 오지 않았거나 값이 이상하면 None."""
    out = {}
    for k in "hsk":
        have = list(old.get(k, []))
        last = tuple(have[-1] if have else frozen[k][-1])
        for d, v in fetched[k]:
            if d <= last[0] or d > want:
                continue
            if abs(v / last[1] - 1) > LIMIT:
                print(f"[ms] {k} {d} {last[1]} → {v} 하루 등락이 너무 크다. 쓰지 않는다", file=sys.stderr)
                return None
            have.append([d, v])
            last = (d, v)
        if last[0] != want:
            print(f"[ms] {k} 마지막 종가 {last[0]} ≠ {want}, 쓰지 않는다", file=sys.stderr)
            return None
        out[k] = have
    return {"asof": want, **out}


def collect(conf, frozen, old, now):
    import earnings_pages as ep
    import kr_official_closes as ko
    iso = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    want = iso(ko.last_closed_session(now))
    since = (old["asof"] if old else frozen["h"][-1][0])
    days = (now.date() - date.fromisoformat(since)).days + 10
    fetched = {k: [(iso(str(r["localDate"])), int(r["closePrice"])) for r in ko.official_day_rows(c, now=now, days=days) if r.get("closePrice")]
               for k, c in conf["codes"].items()}
    fetched["k"] = kospi_rows(ep, since)
    return append_new(old or {}, frozen, fetched, want)


def kospi_rows(ep, since):
    a = (date.fromisoformat(since) - timedelta(days=5)).strftime("%Y%m%d")
    b = datetime.now(KST).strftime("%Y%m%d")
    rows = ep._get(f"https://api.stock.naver.com/chart/domestic/index/KOSPI/day?startDateTime={a}0000&endDateTime={b}0000")
    return [(f"{d[:4]}-{d[4:6]}-{d[6:]}", float(r["closePrice"])) for r in rows for d in [str(r["localDate"])] if r.get("closePrice")]


# ---------------------------------------------------------------- 계산

def at(rows, d):
    return max(i for i, (x, _) in enumerate(rows) if x <= d)


def add_months(d, m):
    y, mo = divmod(int(d[:4]) * 12 + int(d[5:7]) - 1 + m, 12)
    return f"{y}-{mo + 1:02d}-{min(int(d[8:]), monthrange(y, mo + 1)[1]):02d}"


def measure(rows, d):
    i = at(rows, d)
    base, last = rows[i][1], rows[-1]
    ch = lambda v: (v / base - 1) * 100
    h = {m: ch(rows[at(rows, t)][1]) if (t := add_months(d, m)) <= last[0] else None for m in (3, 6, 12)}
    j = min(range(i, at(rows, add_months(d, 24)) + 1), key=lambda q: rows[q][1])
    return {"i": i, "base": base, "h": h, "low": {"d": rows[j][0], "pct": ch(rows[j][1]), "td": j - i}, "now": ch(last[1])}


def months_between(a, b):
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    return (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)


# ---------------------------------------------------------------- 화면

def _line(pts):
    return "M" + " L".join(f"{a},{b}" for a, b in pts)


def overlay(conf, rows, M):
    """경고한 날을 0으로 맞춘 세 선. 이름표는 선 끝, 바닥은 빈 동그라미."""
    bot = min(-74, min(m["low"]["pct"] for m in M.values()) - 14)
    x = lambda j: round(j / W * 100, 2)
    y = lambda v: round((TOP - v) / (TOP - bot) * 100, 2)
    out = {"ticks": [{"v": sg(v, 0) if v else "0%", "y": y(v), "z": v == 0} for v in (100, 50, 0, -50)], "lines": []}
    for c in conf["calls"]:
        m = M[c["n"]]
        pts = [(rows[m["i"] + j][1] / m["base"] - 1) * 100 for j in range(min(W, len(rows) - 1 - m["i"]) + 1)]
        cut = next((j for j, v in enumerate(pts) if v > TOP), None)
        use = pts[:cut] if cut else pts
        done = len(pts) > W
        kind = "cut" if cut else "end" if done else "now"
        L = {"n": c["n"], "t": c["t"], "d": _line([(x(j), y(v)) for j, v in enumerate(use)]), "x": x(len(use) - 1), "y": 0 if cut else y(use[-1]),
             "kind": kind, "v": sg(pts[-1], 0), "low": None, "side": "l" if x(len(use) - 1) < 18 else "r" if x(len(use) - 1) > 82 else ""}
        lo = m["low"]
        if kind != "now" and lo["td"] <= W and lo["pct"] < -8:
            L["low"] = {"x": x(lo["td"]), "y": y(lo["pct"]), "t": f"{lo['td']}일째 {sg(lo['pct'], 0)}", "side": "r" if x(lo["td"]) > 82 else ""}
        out["lines"].append(L)
    return out


def target_chart(conf, rows, k):
    """목표가 점과 주가(로그). 세로 막대는 바꾸기 전 값에서 옮긴 폭."""
    a = date(2021, 7, 1).toordinal()
    b = max(date(2027, 1, 31).toordinal(), date.fromisoformat(rows[-1][0]).toordinal() + 30)
    vals = [v for _, v in rows] + [t["to"] for t in conf["targets"][k]]
    (lo, hi), ticks = YSCALE[k]
    lo, hi = min(lo, min(vals) * .9), max(hi, max(vals) * 1.1)
    x = lambda d: round((date.fromisoformat(d).toordinal() - a) / (b - a) * 100, 2)
    y = lambda v: round((math.log(hi) - math.log(v)) / (math.log(hi) - math.log(lo)) * 100, 2)
    pts = [r for i, r in enumerate(rows) if i % 5 == 0 or i == len(rows) - 1]
    dots = []
    for t in conf["targets"][k]:
        px = rows[at(rows, t["d"])][1]
        c = "k" if t["from"] is None else "up" if t["to"] > t["from"] else "dn"
        d = date.fromisoformat(t["d"])
        dots.append({"c": c, "x": x(t["d"]), "y": y(t["to"]), "top": min(y(t["to"]), y(t["from"])) if t["from"] else None,
                     "h": round(abs(y(t["to"]) - y(t["from"])), 2) if t["from"] else None,
                     "tip": f"{t.get('label') or f'{d.year}.{d.month}.{d.day}'}|목표가 {won(t['from']) + ' → ' if t['from'] else ''}{won(t['to'])}원|그날 주가 {won(px)}원 · 목표가가 {sg((t['to'] / px - 1) * 100, 0)}"})
    return {"ticks": [{"v": won(v), "y": y(v)} for v in ticks], "line": _line([(x(d), y(v)) for d, v in pts]), "dots": dots,
            "now": {"x": x(rows[-1][0]), "y": y(rows[-1][1])},
            "years": [{"t": q, "x": x(f"{q}-01-01")} for q in range(2022, date.fromordinal(b).year + 1) if x(f"{q}-01-01") < 97]}


def table(conf, M, n):
    """카드 아래 표. 1년이 지나지 않은 경고는 3개월·지금까지·가장 낮았던 날만."""
    done = M["h"][n]["h"][12] is not None
    cell = lambda v: {"v": sg(v, 0 if abs(v) >= 100 else 1), "c": cls(v)} if v is not None else {"v": "아직", "c": ""}
    rows = []
    for k in "hs":
        m = M[k][n]
        cs = [cell(m["h"][q]) for q in (3, 6, 12)] if done else [cell(m["h"][3]), cell(m["now"])]
        rows.append({"name": conf["names"][k], "cells": cs, "low": sg(m["low"]["pct"]), "low_d": dlabel(m["low"]["d"])[2:].split(" ")[0]})
    return {"head": ["3개월", "6개월", "1년", "2년 안 바닥"] if done else ["3개월", "지금까지", "가장 낮았던 날"], "rows": rows}


def context(conf, px, asof):
    M = {k: {c["n"]: measure(px[k], c["d"]) for c in conf["calls"]} for k in "hs"}
    ks = px["k"]
    r1, r2, r3 = (M["h"][n] for n in "123")
    i1, i3 = at(ks, conf["calls"][0]["d"]), at(ks, conf["calls"][2]["d"])
    k_low = min(ks[i1:at(ks, "2022-12-31") + 1], key=lambda r: r[1])
    now = []
    for k in "hs":
        t, p = conf["targets"][k][-1]["to"], px[k][-1][1]
        now.append({"name": conf["names"][k], "px": won(p), "tg": won(t), "w": min(100, round(p / t * 100)), "gap": abs(round((p / t - 1) * 100)), "over": p > t})
    over = [r["over"] for r in now]
    re_ = (px["h"][-1][1] / px["h"][at(px["h"], conf["reentry"])][1] - 1) * 100
    k3 = (ks[-1][1] / ks[i3][1] - 1) * 100
    low_ko = f"{int(k_low[0][:4])}년 {int(k_low[0][5:7])}월까지 {abs((k_low[1] / ks[i1][1] - 1) * 100):.0f}%"
    js = {k: {c["n"]: [round((v / M[k][c["n"]]["base"] - 1) * 100, 1) for _, v in px[k][M[k][c["n"]]["i"]:][:W + 1]] for c in conf["calls"]} for k in "hs"}
    tdate = conf["targets"]["h"][-1]["d"]
    return {"c": conf, "asof_label": mdw(asof), "url": f"/views/{conf['id']}/", "names": conf["names"],
            "kpis": [("1", "2021년 경고", sg(r1["low"]["pct"], 0), cls(r1["low"]["pct"]), f"SK하이닉스 바닥, {months_between(conf['calls'][0]['d'], r1['low']['d'])}개월 뒤"),
                     ("2", "2024년 경고", sg(r2["h"][12], 0), cls(r2["h"][12]), "SK하이닉스 1년 뒤"),
                     ("3", "올해 7월 경고" if asof < "2027" else "2026년 7월 경고", sg(r3["now"], 0), cls(r3["now"]), "SK하이닉스 지금까지")],
            "ov": {k: overlay(conf, px[k], M[k]) for k in "hs"}, "tg": {k: target_chart(conf, px[k], k) for k in "hs"},
            "xax": [{"x": round(j / W * 100, 2), "t": t} for j, t in ((0, "경고한 날"), (62, "3개월"), (124, "6개월"), (246, "1년"), (340, "1년 5개월"))],
            "tb": {n: table(conf, M, n) for n in "123"},
            "m1_6": sg(r1["h"][6], 0), "m2_12": sg(r2["h"][12], 0), "s2_low": sg(M["s"]["2"]["low"]["pct"]), "m3": sg(r3["now"], 0), "m3c": cls(r3["now"]),
            "m3_low": sg(r3["low"]["pct"], 0), "now": now, "t_label": f"{int(tdate[:4])}년 {int(tdate[5:7])}월 {int(tdate[8:])}일",
            "now_say": ("주가는 이미 <b>내린 목표가보다도 아래</b>에 있어요." if not any(over) else "지금 주가는 두 회사 모두 <b>그 목표가를 넘었어요.</b>" if all(over) else
                        "지금 주가는 한 곳만 <b>그 목표가를 넘었어요.</b>"),
            "none_over": not any(over), "k_low": low_ko, "k3": f"{abs(k3):.0f}% {'내렸어요' if k3 < 0 else '올랐어요'}", "re": sg(re_, 0),
            "js": json.dumps({"W": W, "D": js}, separators=(",", ":"))}


def home_row(conf, px, asof):
    m = measure(px["h"], conf["calls"][2]["d"])
    pts = [i for i in range(len(px["h"])) if i % 10 == 0 or i == len(px["h"]) - 1]
    marks = [{"i": max(q for q, i in enumerate(pts) if i <= at(px["h"], c["d"])), "c": COLORS[c["n"]]} for c in conf["calls"]]
    t = conf["targets"]["h"][-1]
    return {"type": "call", "id": conf["id"], "url": f"/views/{conf['id']}/", "asof": asof, "k": "모건스탠리 · 반도체 경고 세 번",
            "title": "첫 겨울은 늦게 왔고, 두 번째는 옆집에 왔다", "pre": "2026년 7월 경고 뒤 SK하이닉스", "since": round(m["now"], 1),
            "note": f"{int(t['d'][5:7])}월 목표가 {won(t['to'])}원, 주가 {won(px['h'][-1][1])}원",
            "spark": [round(math.log(px["h"][i][1]), 3) for i in pts], "marks": marks}


def put_home_row(row):
    """views-home.json에서 이 글 줄만 바꾼다. 파일이 없으면 아침 잡이 만들 때까지 둔다."""
    if not HOME_FILE.exists():
        return
    d = json.loads(HOME_FILE.read_text(encoding="utf-8"))
    ids = [r.get("id") for r in d["rows"]]
    if row["id"] in ids:
        d["rows"][ids.index(row["id"])] = row
    else:
        d["rows"].insert(min(1, len(d["rows"])), row)
    HOME_FILE.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def render(conf, px, asof) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = context(conf, px, asof)
    url = f"{SITE_BASE}{ctx['url']}"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("시장 전망", "/stocks/"), ("모건스탠리 반도체 겨울", ctx["url"])]))]})
    out = out_dir(conf) / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    blocked = gate_write(out, make_env().get_template("pages/ms_winter.html").render(**ctx), url)
    if not blocked:
        print(f"[ms] 모건스탠리 반도체 겨울 페이지 → {out}")
    return not blocked


def saved(conf):
    path = out_dir(conf) / "data.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def run(today: date, render_only=False):
    """아침 잡(investor_views.py)용 — 저장된 값으로 홈 줄만 낸다. 한국 종가는 저녁 마감 잡이 쌓는다."""
    conf, frozen = load()
    data = saved(conf)
    px = merged(frozen, data)
    asof = data["asof"] if data else px["h"][-1][0]
    return (render(conf, px, asof) if render_only else False), (asof, home_row(conf, px, asof))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-only", action="store_true", help="저장된 종가로 페이지만 다시 쓴다")
    a = ap.parse_args()
    conf, frozen = load()
    data = saved(conf)
    if not a.render_only:
        new = collect(conf, frozen, data, datetime.now(KST))
        if not new:
            return 1
        data = new
        path = out_dir(conf) / "data.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    px = merged(frozen, data)
    asof = data["asof"] if data else px["h"][-1][0]
    if not render(conf, px, asof):
        return 1
    put_home_row(home_row(conf, px, asof))
    return 0


if __name__ == "__main__":
    sys.exit(main())
