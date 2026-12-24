# 유명 투자자의 시장 발언과 그 뒤 지수 움직임을 점검하는 페이지(/views/{id}/)와 홈 블록 파일을 만든다
"""시장 전망(처음 이름은 거장들의 시장 전망, 2026-12-21, 시안 docs/prototypes/2026-12-21-ackman-calls.html).

발언 날짜·원문·맥락은 scripts/config/investor_views.json에 손으로 적고(출처 필수), 숫자는 전부 여기서
야후 일봉으로 계산한다(§0). 기준 = 발언 날(주말·휴장이면 직전 거래일) 종가.
  바닥 = 기준일과 그 뒤 20거래일(21개 종가) 중 가장 낮은 종가 — 20거래일이 지나기 전엔 '진행 중'.
  1·3·6개월·1년 = 21·63·126·252거래일 뒤 종가. 아직 오지 않은 칸은 비운다.
  1년 고점 대비 = 기준일까지 252거래일 중 가장 높은 종가와의 거리.
마지막 일봉이 직전 미국장(prev_us_session)이 아니면 쓰지 않는다 — 직전 파일·페이지가 남는다(§14·§20).
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
CONFIG = ROOT / "scripts" / "config" / "investor_views.json"
OUT_DIR = ROOT / "web" / "views"
HOME_FILE = ROOT / "web" / "data" / "views-home.json"
KST = timezone(timedelta(hours=9))
WD = "월화수목금토일"
LOW_WIN = 20                       # 기준일 뒤 20거래일까지 바닥을 찾는다
HORIZONS = (21, 63, 126, 252)
TAG = {"buy": "매수", "warn": "경고", "both": "경고 + 매수"}
BUYISH = ("buy", "both")


def sg(v, d=1):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}%"


def md(s):
    d = date.fromisoformat(s)
    return f"{d.month}/{d.day}"


def mdw(s):
    return f"{md(s)}({WD[date.fromisoformat(s).weekday()]})"


def dlabel(s):
    d = date.fromisoformat(s)
    return f"{d.year}.{d.month}.{d.day} ({WD[d.weekday()]})"


def pct(a, b):
    return round((a / b - 1) * 100, 2)


# ---------------------------------------------------------------- 계산

def measure(call, rows):
    """rows = [(날짜, 종가)] 오래된 순. 발언 하나의 기준·바닥·기간별 등락."""
    dates = [d for d, _ in rows]
    closes = [c for _, c in rows]
    idx = [k for k, d in enumerate(dates) if d <= call["said"]]
    if not idx:
        return None
    i = idx[-1]
    ref = closes[i]
    last = len(closes) - 1
    out = {"said": call["said"], "ref": dates[i], "ref_close": round(ref, 2),
           "from_high": pct(ref, max(closes[max(0, i - 252):i + 1])),
           "elapsed": last - i, "since": pct(closes[-1], ref), "low": None, "next": None,
           "h": {str(h): (pct(closes[i + h], ref) if i + h <= last else None) for h in HORIZONS}}
    if i + LOW_WIN <= last:
        lo = min(range(i, i + LOW_WIN + 1), key=lambda k: closes[k])
        out["low"] = {"d": dates[lo], "td": lo - i, "pct": pct(closes[lo], ref)}
    elif i + 1 <= last:
        out["next"] = {"d": dates[i + 1], "pct": pct(closes[i + 1], ref)}
    return out


def chart_points(rows, calls):
    """그래프용 — 주마다 마지막 종가 + 기준일·바닥일. 첫 발언 해 1월부터."""
    start = f"{min(c['ref'] for c in calls)[:4]}-01-01"
    keep = {c["ref"] for c in calls} | {c["low"]["d"] for c in calls if c["low"]}
    pts = []
    for k, (d, c) in enumerate(rows):
        if d < start:
            continue
        last_of_week = k + 1 == len(rows) or date.fromisoformat(rows[k + 1][0]).isocalendar()[:2] != date.fromisoformat(d).isocalendar()[:2]
        if last_of_week or d in keep:
            pts.append([d, round(c, 2)])
    return pts


def collect(person, today: date):
    import midterm_compare as mc
    from session_label import prev_us_session
    rows = [(d, c) for d, _, _, c in mc.fetch_daily(person["symbol"])]
    want = prev_us_session(today)
    if not rows or not want or rows[-1][0] != want.isoformat():
        print(f"[views] {person['name']} — 마지막 종가 {rows[-1][0] if rows else None} ≠ 직전 미국장 {want}, 쓰지 않는다", file=sys.stderr)
        return None
    calls = []
    for n, c in enumerate(person["calls"], 1):
        m = measure(c, rows)
        if m:
            calls.append({"n": n, **m})
    return {"id": person["id"], "asof": rows[-1][0], "close": round(rows[-1][1], 2),
            "calls": calls, "points": chart_points(rows, calls),
            "collected": datetime.now(KST).isoformat(timespec="minutes")}


# ---------------------------------------------------------------- 화면

def _range(vals, fmt):
    vals = sorted(vals)
    if not vals:
        return None
    return fmt(vals[0]) if vals[0] == vals[-1] else f"{fmt(vals[0])}~{fmt(vals[-1])}"


def card(person, cfg, m, asof):
    hi = ("1년 고점 근처였어요" if m["from_high"] > -0.5 else
          f"1년 고점보다 <b>{abs(m['from_high']):.1f}%</b> 아래였어요")
    if m["ref"] != m["said"]:
        hi += f"(직전 거래일 {md(m['ref'])} 종가 기준)"
    if m["low"]:
        lo = m["low"]
        low = (f"그 뒤 {LOW_WIN}거래일 동안 기준 종가 아래로 내려가지 않았어요" if lo["td"] == 0 else
               f"{lo['td']}거래일 뒤 {md(lo['d'])} 바닥 · 기준 종가보다 <b class='dn'>{sg(lo['pct'])}</b>")
        tip_low = (f"{LOW_WIN}거래일 동안 기준 아래로 안 내려감" if lo["td"] == 0 else
                   f"{lo['td']}거래일 뒤 바닥 {sg(lo['pct'])}")
    elif m["next"]:
        nx = m["next"]
        cls = "up" if nx["pct"] > 0 else "dn"
        low = f"다음 날 {md(nx['d'])} <b class='{cls}'>{sg(nx['pct'])}</b>"
        tip_low = f"다음 날 {sg(nx['pct'])}"
        if nx["d"] != asof:
            low += f" · {md(asof)}까지 <b class='{'up' if m['since'] > 0 else 'dn'}'>{sg(m['since'])}</b>"
            tip_low += f" · {md(asof)}까지 {sg(m['since'])}"
    else:
        low = "아직 다음 거래일이 오지 않았어요"
        tip_low = "다음 거래일 전"
    last_h = next(((k, v) for k, v in reversed(list(m["h"].items())) if v is not None), None)
    if last_h and m["low"]:
        tip_low += f" · {dict(zip(('21', '63', '126', '252'), ('1개월', '3개월', '6개월', '1년')))[last_h[0]]} {sg(last_h[1])}"
    cells = [(lbl, m["h"][k]) for k, lbl in zip(("21", "63", "126", "252"), ("1개월", "3개월", "6개월", "1년"))]
    return {"n": m["n"], "kind": cfg["kind"], "tag": TAG[cfg["kind"]] + ("" if m["low"] else " · 진행 중"),
            "date": dlabel(cfg["said"]), "where": cfg["where"], "quote": cfg["quote"], "short": cfg["short"],
            "ctx": f"{cfg['context']} {hi}.", "low": low, "tip_low": tip_low, "note": cfg.get("note", ""),
            "cells": [{"k": k, "v": (sg(v) if v is not None else "진행 중"),
                       "cls": ("up" if v and v > 0 else "dn" if v and v < 0 else "tbd")} for k, v in cells],
            "ref": m["ref"], "ref_close": m["ref_close"], "said": cfg["said"], "low_d": m["low"]["d"] if m["low"] else None,
            "sources": cfg.get("sources", [])}


def chart(points, cards):
    """HTML로 겹칠 좌표(%) — 그래프는 SVG로 늘려 그리고 글자·점은 HTML이다(§65 — 모바일에서 글자가 눌리지 않게)."""
    y0 = int(points[0][0][:4])
    y1 = int(points[-1][0][:4])
    d0 = date(y0, 1, 1)
    d1 = date(y1, 12, 31)
    span = (d1 - d0).days
    vals = [v for _, v in points]
    lo = int(min(vals) // 1000 * 1000)
    hi = int(-(-max(vals) * 1.08 // 1000) * 1000)
    X = lambda d: round((date.fromisoformat(d) - d0).days / span * 100, 3)
    Y = lambda v: round((hi - v) / (hi - lo) * 100, 3)
    line = " ".join(f"{'M' if k == 0 else 'L'}{X(d)},{Y(v)}" for k, (d, v) in enumerate(points))
    area = f"{line} L{X(points[-1][0])},100 L{X(points[0][0])},100 Z"
    step = 2000 if hi - lo > 4000 else 1000
    ticks = [{"v": f"{v:,}", "y": Y(v)} for v in range(lo - lo % step + (step if lo % step else 0), hi + 1, step)]
    years = [{"t": str(y), "x": X(f"{y}-01-01")} for y in range(y0, y1 + 1)]
    val = dict(points)
    marks = [{"n": c["n"], "kind": c["kind"], "x": X(c["ref"]), "y": Y(val[c["ref"]]),
              "lx": X(c["low_d"]) if c["low_d"] else None, "ly": Y(val[c["low_d"]]) if c["low_d"] else None} for c in cards]
    js = {"d0": d0.isoformat(), "d1": d1.isoformat(), "lo": lo, "hi": hi, "pts": points,
          "calls": [{"n": c["n"], "ref": c["ref"], "said": c["said"], "tag": c["tag"], "short": c["short"], "low": c["tip_low"]} for c in cards]}
    return {"line": line, "area": area, "ticks": ticks, "years": years, "marks": marks,
            "js": json.dumps(js, ensure_ascii=False, separators=(",", ":"))}


def context(person, data):
    cfgs = person["calls"]
    cards = [card(person, cfgs[m["n"] - 1], m, data["asof"]) for m in data["calls"]]
    buy = [m for m in data["calls"] if cfgs[m["n"] - 1]["kind"] in BUYISH]
    days = [m["low"]["td"] for m in buy if m["low"]]
    year = [m["h"]["252"] for m in buy if m["h"]["252"] is not None]
    kpis = [("‘싸다·산다’ 발언", f"{len(buy)}번", ""),
            ("바닥까지 걸린 날", _range(days, lambda v: str(v)) + "거래일" if days else "—", ""),
            ("1년 뒤 " + person["index_name"], _range(year, lambda v: f"+{v:.0f}" if v > 0 else f"{v:.0f}") + "%" if year else "—",
             "up" if year and min(year) > 0 else "")]
    srcs = [s for c in cfgs for s in c.get("sources", [])] + person.get("extra_sources", [])
    return {"p": person, "d": data, "cards": cards, "kpis": kpis, "chart": chart(data["points"], cards),
            "asof_label": mdw(data["asof"]), "sources": srcs, "url": f"/views/{person['id']}/"}


def home_row(person, data):
    """홈 블록 한 줄 — 가장 최근 발언. 작은 그래프는 최근 2년 주간 종가와 그 안의 발언 점."""
    cfgs = person["calls"]
    last = data["calls"][-1]
    cfg = cfgs[last["n"] - 1]
    past = [m["low"]["td"] for m in data["calls"][:-1] if cfgs[m["n"] - 1]["kind"] in BUYISH and m["low"]]
    cut = (date.fromisoformat(data["asof"]) - timedelta(days=730)).isoformat()
    sp = [p for p in data["points"] if p[0] >= cut]
    marks = [{"i": next(k for k, p in enumerate(sp) if p[0] == m["ref"]), "kind": cfgs[m["n"] - 1]["kind"]}
             for m in data["calls"] if m["ref"] >= sp[0][0]]
    return {"id": person["id"], "name": person["name"], "url": f"/views/{person['id']}/",
            "said": cfg["said"], "where": cfg["where"], "quote": cfg.get("home_quote") or cfg["short"].strip("“”"),
            "index_name": person["index_name"], "since": last["since"], "past_days": past,
            "spark": [p[1] for p in sp], "marks": marks}


def render(person, data) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = context(person, data)
    url = f"{SITE_BASE}{ctx['url']}"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("시장 전망", "/stocks/"),
                                                    (person["name"], ctx["url"])]))]})
    out = OUT_DIR / person["id"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    blocked = gate_write(out, make_env().get_template("pages/investor_view.html").render(**ctx), url)
    if not blocked:
        print(f"[views] {person['name']} 페이지 → {out}")
    return not blocked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="기준 날짜(KST), 없으면 오늘")
    ap.add_argument("--render-only", action="store_true", help="저장된 data.json으로 페이지만 다시 쓴다")
    a = ap.parse_args()
    today = date.fromisoformat(a.date) if a.date else datetime.now(KST).date()
    conf = json.loads(CONFIG.read_text(encoding="utf-8"))
    rows, ok = [], False
    import ms_winter                       # 모건스탠리 반도체 겨울(2026-12-24) — 저장된 종가로 줄만 낸다(종가는 저녁 마감 잡이 쌓는다)
    import santa_line                      # 산타랠리와 7,428(2026-12-24) — 홈 블록 맨 위 줄
    import street_targets                  # 월가 연말 목표치(2026-12-22) — 그다음 줄. 어느 쪽이 실패해도 나머지 줄은 그대로 쓴다
    for name, mod in (("산타랠리와 7,428", santa_line), ("모건스탠리 반도체 겨울", ms_winter), ("월가 목표치", street_targets)):
        try:
            done, row = mod.run(today, a.render_only)
            ok = done or ok
            if row:
                rows.append(row)
        except Exception as e:
            print(f"[views] {name} 실패 — 그 줄만 뺀다: {e}", file=sys.stderr)
    for person in conf["people"]:
        path = OUT_DIR / person["id"] / "data.json"
        prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        data = None
        if not a.render_only:
            try:
                data = collect(person, today)
            except Exception as e:
                print(f"[views] {person['name']} 수집 실패 — 직전 파일을 둔다: {e}", file=sys.stderr)
        if data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            ok = render(person, data) or ok
        elif a.render_only and prev:
            data = prev
            ok = render(person, data) or ok
        else:
            data = prev
        if data:
            rows.append((data["asof"], home_row(person, data)))
    if rows:
        HOME_FILE.parent.mkdir(parents=True, exist_ok=True)
        HOME_FILE.write_text(json.dumps({"asof": max(d for d, _ in rows), "next": conf.get("home_next", ""),
                                         "rows": [r for _, r in rows]},
                                        ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
