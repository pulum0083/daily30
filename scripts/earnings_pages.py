# 미국 AI 기업 실적 이벤트 페이지(/earnings/{id}/)와 홈 '실적 발표' 줄 파일을 만드는 스크립트
"""
python3 scripts/earnings_pages.py --date YYYY-MM-DD   # 수집 → web/earnings/{id}/data.json → 페이지·홈 줄 파일
python3 scripts/earnings_pages.py --render-only        # 저장된 data.json으로 페이지만 다시 그린다

회사별 공시·공지에서 확인한 사실(발표 일정·지난 분기·회사 전망·발표 전 타이틀)은
scripts/config/earnings_events.json 한 곳에 둔다. 나머지 숫자(시장 예상·지난 반응·발표 뒤 결과)는
야후·네이버 실측으로 채우고, 그 날짜의 값이 없으면 비운다(§0·§45).
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CONFIG = ROOT / "scripts" / "config" / "earnings_events.json"
OUT_DIR = ROOT / "web" / "earnings"
HOME_FILE = ROOT / "web" / "data" / "earnings-home.json"
KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0"}
WD = "월화수목금토일"
HISTORY_N = 12          # 지난 발표 몇 번을 표에 싣나
SHOW_AFTER_DAYS = 3     # 한국 반응일 뒤 며칠까지 홈에 남기나
KR_READ = [("000660.KS", "SK하이닉스", "hynix"), ("005930.KS", "삼성전자", "sec")]


# ---------------------------------------------------------------- 원천

def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.load(r)


@functools.lru_cache(maxsize=None)      # 회사 10곳이 같은 시세를 되풀이해 받지 않게
def yahoo_daily(sym, rng="4y"):
    """{거래소 현지 날짜: {open, close}}."""
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d")["chart"]["result"][0]
    tz = timezone(timedelta(seconds=r["meta"]["gmtoffset"]))
    q = r["indicators"]["quote"][0]
    return {datetime.fromtimestamp(t, tz).date().isoformat(): {"open": q["open"][i], "close": q["close"][i]}
            for i, t in enumerate(r.get("timestamp") or []) if q["close"][i] is not None}


def yahoo_hourly(sym):
    """[(UTC 시각, 종가)] — 장전·장후 포함 1시간봉 2년치."""
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2y&interval=1h&includePrePost=true")["chart"]["result"][0]
    return [(datetime.fromtimestamp(t, timezone.utc), c)
            for t, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0]["close"]) if c is not None]


@functools.lru_cache(maxsize=None)      # 회사 10곳이 같은 시세를 되풀이해 받지 않게
def naver_kospi():
    end = date.today()
    rows = _get(f"https://api.stock.naver.com/chart/domestic/index/KOSPI/day"
                f"?startDateTime={end - timedelta(days=1500):%Y%m%d}0000&endDateTime={end:%Y%m%d}2359")
    return {f'{r["localDate"][:4]}-{r["localDate"][4:6]}-{r["localDate"][6:]}':
            {"open": float(r["openPrice"]), "close": float(r["closePrice"])} for r in rows}


@functools.lru_cache(maxsize=None)
def earnings_history(ticker):
    """[(미국 날짜, 예상 EPS, 실제 EPS|None)] 최신순 — 미국 장 마감 뒤(16시) 발표만."""
    import warnings
    warnings.filterwarnings("ignore")
    import yfinance as yf
    df = yf.Ticker(ticker).get_earnings_dates(limit=HISTORY_N + 8)
    out = []
    for ts, row in df.iterrows():
        if ts.hour < 16:          # 장 전 발표는 한국 반응일 계산이 달라 뺀다
            continue
        est, act = row.get("EPS Estimate"), row.get("Reported EPS")
        out.append((ts.date().isoformat(), None if est != est else float(est), None if act != act else float(act)))
    return out


def consensus(ticker):
    """야후 애널리스트 집계 — 다음 발표의 EPS·매출 예상. 실패하면 None."""
    import warnings
    warnings.filterwarnings("ignore")
    import yfinance as yf
    try:
        c = yf.Ticker(ticker).calendar or {}
    except Exception:
        return None
    if not c.get("Earnings Average"):
        return None
    return {"eps": round(c["Earnings Average"], 2), "eps_lo": c.get("Earnings Low"), "eps_hi": c.get("Earnings High"),
            "rev": round(c["Revenue Average"] / 1e8) if c.get("Revenue Average") else None,
            "rev_lo": round(c["Revenue Low"] / 1e8) if c.get("Revenue Low") else None,
            "rev_hi": round(c["Revenue High"] / 1e8) if c.get("Revenue High") else None}


# ---------------------------------------------------------------- 계산(순수 함수)

def pct_change(series, day):
    """day 종가 ÷ 직전 거래일 종가 − 1(%). day가 없으면 None."""
    if day not in series:
        return None
    days = sorted(series)
    i = days.index(day)
    if i == 0:
        return None
    return round((series[day]["close"] / series[days[i - 1]]["close"] - 1) * 100, 2)


def open_gap(series, day):
    if day not in series:
        return None
    days = sorted(series)
    i = days.index(day)
    return round((series[day]["open"] / series[days[i - 1]]["close"] - 1) * 100, 2) if i else None


def after_hours_0700kst(hourly, us_day, regular_close):
    """미국 날짜 us_day 장 마감 뒤, 한국 시간 07:00(22:00 UTC)에 끝나는 1시간봉 종가 기준 등락(%). 없으면 None.

    한국 장은 미국의 다음 날 정규장보다 먼저 열린다 — 한국이 보는 건 이 시간외 가격이다.
    """
    lo = datetime.fromisoformat(us_day + "T20:00:00+00:00")
    hi = datetime.fromisoformat(us_day + "T21:25:00+00:00")
    hits = [c for t, c in hourly if lo <= t <= hi]
    return round((hits[-1] / regular_close - 1) * 100, 2) if hits and regular_close else None


def next_day(series, after):
    days = [d for d in sorted(series) if d > after]
    return days[0] if days else None


def reaction(us_day, ticker_daily, hourly, kr, kospi):
    """미국 날짜 us_day 장 마감 뒤 발표의 반응. 그 날짜의 값이 없는 칸은 None(지어내지 않는다)."""
    us_next = next_day(ticker_daily, us_day)
    kr_day = next_day(kospi, us_day)            # 발표가 한국 시간 다음 날 새벽이라 그날이 첫 반응일
    base = ticker_daily.get(us_day, {}).get("close")
    out = {"us_next": us_next, "kr_day": kr_day,
           "ah": after_hours_0700kst(hourly, us_day, base) if base else None,
           "next": pct_change(ticker_daily, us_next) if us_next else None,
           "kospi_gap": open_gap(kospi, kr_day) if kr_day else None}
    for _, _, key in KR_READ:
        out[key] = pct_change(kr[key], kr_day) if kr_day else None
    return out


def same_dir(a, b):
    return a is not None and b is not None and a != 0 and b != 0 and (a > 0) == (b > 0)


def stats(rows):
    """지난 기록 요약 — 문장에 쓰는 숫자. rows는 실제 EPS가 있는 지난 발표."""
    n = len(rows)
    beat = sum(1 for r in rows if r["eps_act"] is not None and r["eps_est"] is not None and r["eps_act"] > r["eps_est"])
    nexts = [r["next"] for r in rows if r["next"] is not None]
    up = sum(1 for v in nexts if v > 0)
    ah = [r for r in rows if r["ah"] is not None]
    return {"n": n, "beat": beat, "next_n": len(nexts), "next_up": up, "next_dn": len(nexts) - up,
            "ah_n": len(ah), "ah_hynix_same": sum(same_dir(r["ah"], r["hynix"]) for r in ah),
            "ah_kospi_same": sum(same_dir(r["ah"], r["kospi_gap"]) for r in ah),
            "next_big10": sum(1 for v in nexts if abs(v) >= 10),
            "next_max": max(nexts, key=abs) if nexts else None}


def josa(word, pair=("이", "가")):
    """받침이 있으면 앞, 없으면 뒤(한글 끝 글자 기준, 영문·숫자는 받침 없음으로 본다)."""
    ch = word[-1]
    if "가" <= ch <= "힣":
        return pair[0] if (ord(ch) - 0xAC00) % 28 else pair[1]
    return pair[1]


def sg(v, d=1):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}%"


def post_title(name, res):
    """발표 뒤 타이틀 — 시간외 반응과 그날 SK하이닉스로만 쓴다(숫자는 실측 그대로). 시간외가 없으면 None."""
    ah = res.get("ah")
    if ah is None:
        return None
    if ah >= 3:
        head = f"{name}{josa(name)} 웃었다, 시간외 {sg(ah)}"
    elif ah <= -3:
        head = f"{name}{josa(name)} 미끄러졌다, 시간외 {sg(ah)}"
    else:
        head = f"{name} 실적에 시간외는 {sg(ah)}, 덤덤했다"
    hy = res.get("hynix")
    if hy is None:
        return head
    return f"{head} — 하이닉스는 {'나란히' if same_dir(ah, hy) else '거꾸로'} {sg(hy)}"


def kday(s):
    d = date.fromisoformat(s)
    return f"{d.month}/{d.day}({WD[d.weekday()]})"


def us_open_kst(kr_day):
    """한국 날짜 kr_day 밤 미국 정규장 개장 시각(KST) — 서머타임이면 22:30, 아니면 23:30."""
    from zoneinfo import ZoneInfo
    ny = datetime.fromisoformat(kr_day + "T09:30:00").replace(tzinfo=ZoneInfo("America/New_York"))
    return ny.astimezone(KST).strftime("%H:%M")


def kr_date(us_day):
    """미국 장 마감 뒤 발표 → 한국 날짜는 다음 날."""
    return (date.fromisoformat(us_day) + timedelta(days=1)).isoformat()


def kr_closed(kr_day, now=None):
    """한국 반응일 kr_day의 정규장이 끝나 종가가 확정됐는가(15:40 KST 뒤). 날짜가 없으면 False."""
    if not kr_day:
        return False
    now = now or datetime.now(KST)
    today = now.date().isoformat()
    return kr_day < today or (kr_day == today and now.strftime("%H:%M") >= "15:40")


# ---------------------------------------------------------------- 조립

def collect(ev, today: date, prev: dict | None):
    t = ev["ticker"]
    daily, hourly = yahoo_daily(t), yahoo_hourly(t)
    kr = {key: yahoo_daily(sym) for sym, _, key in KR_READ}
    kospi = naver_kospi()
    overrides = ev.get("eps_override", {})
    past = []
    # 야후 1시간봉은 2년치라 오래된 발표의 시간외 값이 창 밖으로 빠진다 — 지난 실측은 직전 파일 값을 지킨다.
    kept = {r["date"]: r for r in (prev or {}).get("past", []) if r.get("date")}
    for d, est, act in earnings_history(t):
        if d >= ev["us_date"]:
            continue
        act = overrides.get(d, act)
        if act is None:
            continue
        row = {"date": d, "eps_est": est, "eps_act": act, **reaction(d, daily, hourly, kr, kospi)}
        for k, v in kept.get(d, {}).items():
            if row.get(k) is None and v is not None:
                row[k] = v
        past.append(row)
        if len(past) == HISTORY_N:
            break
    # 회사가 날짜를 아직 안 알린 회사(expected)는 us_date가 추정일이라, 지나가도 발표된 것으로 치지 않는다(2026-12-22).
    released = ev.get("date_status") != "expected" and today.isoformat() >= kr_date(ev["us_date"])
    cons = (prev or {}).get("consensus") if released else (consensus(t) or (prev or {}).get("consensus"))
    result = None
    if released:
        res = reaction(ev["us_date"], daily, hourly, kr, kospi)
        eps_act = next((a for d, _, a in earnings_history(t) if d == ev["us_date"]), None)
        res["eps_act"] = eps_act
        if not kr_closed(res.get("kr_day")):
            for _, _, key in KR_READ:     # 반응일 장중엔 야후 오늘 봉이 진행 중 값이라 종가로 쓰지 않는다(§0)
                res[key] = None
        result = res
    last = sorted(daily)[-1]
    return {"id": ev["id"], "asof": last, "close": round(daily[last]["close"], 2),
            "last_pct": pct_change(daily, last), "consensus": cons, "past": past, "result": result,
            "collected": datetime.now(KST).isoformat(timespec="minutes")}


def _num(v, unit):
    if unit == "달러":
        return f"{v:.2f}"
    if unit == "%":                       # 86.25 → 86.25, 87 → 87.0 (발표문 자릿수를 깎지 않는다)
        return f"{v:.2f}" if round(v * 100) % 10 else f"{v:.1f}"
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def _bar_group(k, unit, rows):
    """막대 한 묶음 — rows: (이름, 값 또는 {v,lo,hi}, 칸 종류). 값이 없는 줄은 뺀다. 눈금은 0부터 묶음 최댓값까지."""
    out = []
    for label, val, kind in rows:
        if val is None:
            continue
        lo = hi = None
        if isinstance(val, dict):
            lo, hi = val.get("lo"), val.get("hi")
            if val.get("v") is not None:
                v, txt = val["v"], _num(val["v"], unit)
            elif lo is not None and hi is not None:     # 범위만 있는 전망 — 막대는 가운데까지, 글자는 범위 그대로
                v, txt = (lo + hi) / 2, f"{_num(lo, unit)}~{_num(hi, unit)}"
            else:
                continue
        else:
            v, txt = val, _num(val, unit)
        out.append({"label": label, "v": v, "lo": lo, "hi": hi, "txt": txt, "kind": kind})
    if len(out) < 2:
        return None
    top = max(max(r["v"], r["hi"] or 0) for r in out)
    for r in out:
        r["w"] = round(r["v"] / top * 100, 2)
        if r["lo"] is not None:
            r["lw"], r["hw"] = round(r["lo"] / top * 100, 2), round(r["hi"] / top * 100, 2)
    return {"k": k, "unit": unit, "rows": out}


def bar_groups(ev, data):
    """'무엇을 기대하나요'·'지난 분기는 어땠나요' 막대그래프. 숫자는 설정(회사 발표)과 data.json(야후 집계) 그대로다(§0)."""
    cons = data.get("consensus") or {}
    expect = []
    for b in (ev.get("guide") or {}).get("bars", []):
        c = b.get("cons")
        cv = None
        if c and cons.get(c) is not None:
            cv = {"v": cons[c], "lo": cons.get(f"{c}_lo"), "hi": cons.get(f"{c}_hi")}
            if cv["lo"] is None or cv["hi"] is None:
                cv = cons[c]
        g = _bar_group(b["k"], b["unit"], [("지난 분기", b.get("last"), "last"),
                                           ("회사 전망", b.get("guide"), "guide"),
                                           ("시장 예상", cv, "cons")])
        if g:
            expect.append(g)
    lq = ev.get("last_q") or {}
    qname = lq.get("label", "").split(" · ")[0] or "지난 분기"
    last = [g for g in (_bar_group(b["k"], b["unit"], [("1년 전", b.get("prev"), "prev"), (qname, b.get("now"), "now")])
                        for b in lq.get("bars", [])) if g]
    return expect, last


def eps_chart(data):
    """EPS(조정) 분기별 세로 막대 — 지난 발표(past, 오래된 것부터) + 이번 분기.
    이번 분기는 발표 전엔 시장 예상(점선·범위), 발표 뒤 실제가 들어오면 실제(예상은 눈금). 숫자는 data.json 그대로(§0).
    좌표는 0선 기준 %(bottom·h) — 마이너스 분기(마이크론 2023)는 0선 아래로 그린다."""
    cols = [{"label": f"{r['date'][2:4]}.{int(r['date'][5:7])}", "v": r["eps_act"], "est": r["eps_est"],
             "kind": "act", "lo": None, "hi": None} for r in reversed(data.get("past") or []) if r.get("eps_act") is not None]
    if len(cols) < 4:
        return None
    cons, res = data.get("consensus") or {}, data.get("result") or {}
    if res.get("eps_act") is not None:
        cols.append({"label": "이번", "v": res["eps_act"], "est": cons.get("eps"), "kind": "now", "lo": None, "hi": None})
    elif cons.get("eps") is not None:
        cols.append({"label": "이번", "v": cons["eps"], "est": None, "kind": "cons",
                     "lo": cons.get("eps_lo"), "hi": cons.get("eps_hi")})
    vals = [x for c in cols for x in (c["v"], c["est"], c["lo"], c["hi"]) if x is not None]
    lo_, hi_ = min(0, min(vals)), max(0, max(vals))
    span = (hi_ - lo_) * 1.15 or 1                    # 위쪽 15%는 값 글자 자리
    z = -lo_ / span * 100

    def y(v):
        return round(z + v / span * 100, 2)

    n = len(cols)
    for i, c in enumerate(cols):
        top = y(c["v"])
        c.update(bottom=min(z, top), h=round(abs(top - z), 2), top=max(z, top),
                 est_y=y(c["est"]) if c["est"] is not None else None,
                 lo_y=y(c["lo"]) if c["lo"] is not None else None, hi_y=y(c["hi"]) if c["hi"] is not None else None,
                 txt=f"{c['v']:.2f}", show=(i >= n - 2),               # 값 글자는 마지막 두 칸만(나머진 툴팁)
                 tick=((n - 1 - i) % 3 == 0))                          # 아래 날짜는 끝에서 3칸마다
        c["tip"] = (f"{c['label']} 발표 · 예상 {c['est']:.2f} → 실제 {c['v']:.2f}달러" if c["kind"] == "act" and c["est"] is not None
                    else f"{c['label']} 발표 · 실제 {c['v']:.2f}달러" if c["kind"] == "act"
                    else f"이번 분기 실제 {c['v']:.2f}달러" + (f" · 예상 {c['est']:.2f}" if c["est"] is not None else "") if c["kind"] == "now"
                    else f"이번 분기 시장 예상 {c['v']:.2f}달러" + (f"(범위 {c['lo']:.2f}~{c['hi']:.2f})" if c["lo"] is not None else ""))
    return {"cols": cols, "zero": round(z, 2), "neg": lo_ < 0, "n_past": sum(1 for c in cols if c["kind"] == "act")}


def context(ev, data, today: date):
    st = stats(data["past"])
    bars_expect, bars_last = bar_groups(ev, data)
    res = data.get("result")
    expected = ev.get("date_status") == "expected"
    title = (post_title(ev["name"], res) if res else None) or ev["title_pre"]
    kd = kr_date(ev["us_date"])
    dday = (date.fromisoformat(kd) - today).days
    kdd = date.fromisoformat(kd)
    return {"ev": ev, "d": data, "st": st, "title": title, "kr_day": kd, "kr_label": kday(kd),
            "kr_long": f"{kdd.month}월 {kdd.day}일({WD[kdd.weekday()]})",
            "us_label": kday(ev["us_date"]), "dday": dday, "res": res, "us_open": us_open_kst(kd),
            "expected": expected, "adj": "" if ev.get("eps_kind") == "gaap" else "(조정)",
            "year_ago_label": kday(ev["year_ago"]) if ev.get("year_ago") else None,
            "url": f"/earnings/{ev['id']}/", "bars_expect": bars_expect, "bars_last": bars_last,
            "eps_chart": eps_chart(data)}


def home_fact(ev, st):
    """홈 줄 작은 글씨의 두 번째 사실 — 회사마다 타이틀과 겹치지 않는 것(설정 home_fact).
    ["guide", i] = 회사 전망 i번째 항목, ["next_max"] = 지난 발표 다음 날 가장 크게 움직인 날. 없으면 다음 날 오른 횟수."""
    hf = ev.get("home_fact") or []
    if hf[:1] == ["guide"] and len(hf) > 1:
        k, v, _ = ev["guide"]["items"][hf[1]]
        return f"회사 {k} 전망 {v}"
    if hf[:1] == ["next_max"] and st.get("next_max") is not None:
        return f"지난 {st['next_n']}번 중 가장 크게 움직인 날 {sg(st['next_max'])}"
    return f"지난 {st['next_n']}번 다음 날 {st['next_up']}번 올랐어요"


def home_row(ev, data, today: date):
    """홈 '실적 발표' 줄 — 한국 반응일 뒤 SHOW_AFTER_DAYS일까지만. 설정에 "home": false면 홈에서 뺀다(페이지는 그대로)."""
    if ev.get("home") is False or ev.get("date_status") == "expected":     # 날짜가 안 정해진 회사는 D-day를 말할 수 없다
        return None
    c = context(ev, data, today)
    if c["dday"] < -SHOW_AFTER_DAYS:
        return None
    res, cons, st = c["res"], data.get("consensus") or {}, c["st"]
    if res and res.get("ah") is not None:
        desc = f"시간외(한국 07시) {sg(res['ah'], 2)}"
        if res.get("eps_act") is not None and cons.get("eps"):
            desc += f" · EPS {res['eps_act']:.2f}달러(예상 {cons['eps']:.2f})"
        if res.get("hynix") is not None:
            desc += f" · SK하이닉스 {sg(res['hynix'], 2)}"
    else:
        desc = (f"EPS 예상 {cons['eps']:.2f}달러 · " if cons.get("eps") else "") + home_fact(ev, st)
    return {"id": ev["id"], "name": ev["name"], "kr_day": c["kr_day"], "title": c["title"], "desc": desc,
            "url": c["url"], "done": bool(res and res.get("ah") is not None),
            "bars": [r["next"] for r in reversed(data["past"]) if r["next"] is not None]}


def render(ev, data, today: date) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = context(ev, data, today)
    url = f"{SITE_BASE}/earnings/{ev['id']}/"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("실적 발표 일정", "/earnings/"),
                                                    (f"{ev['name']} 실적", ctx["url"])]))]})
    out = OUT_DIR / ev["id"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    blocked = gate_write(out, make_env().get_template("pages/earnings.html").render(**ctx), url)
    if not blocked:
        print(f"[earnings] {ev['name']} 페이지 → {out}")
    return not blocked


# ---------------------------------------------------------------- 일정표(/earnings/, 2026-12-22)

def dots(past):
    """시간외가 있는 지난 발표(오래된 것부터) — 그날 SK하이닉스가 같은 쪽이었나. 한쪽이라도 없으면 뺀다."""
    return [{"same": same_dir(r["ah"], r["hynix"]), "ah": r["ah"], "hynix": r["hynix"], "date": r["date"]}
            for r in reversed(past) if r.get("ah") is not None and r.get("hynix") is not None]


def hub_context(conf, datas, today: date):
    """일정표 — 다가올 발표(날짜 순), 지나간 발표, 회사별 SK하이닉스 동조 점. 숫자는 각 회사 data.json 그대로다(§0)."""
    up, done, follow = [], [], []
    for ev in conf["events"]:
        d = datas.get(ev["id"])
        if not d:
            continue
        ds = dots(d["past"])
        same = sum(x["same"] for x in ds)
        follow.append({"name": ev["name"], "url": f"/earnings/{ev['id']}/", "dots": ds, "same": same, "n": len(ds)})
        kd = kr_date(ev["us_date"])
        cons, res = d.get("consensus") or {}, d.get("result")
        row = {"name": ev["name"], "url": f"/earnings/{ev['id']}/", "sort": kd, "eps": cons.get("eps"), "res": res,
               "expected": ev.get("date_status") == "expected", "when": ev.get("when"), "kr": kday(kd),
               "year_ago": kday(ev["year_ago"]) if ev.get("year_ago") else None}
        (done if not row["expected"] and kd <= today.isoformat() else up).append(row)
    for o in conf.get("others", []):
        up.append({"name": o["name"], "url": None, "sort": o["sort"], "eps": None, "res": None, "expected": True,
                   "when": o["when"], "kr": None, "year_ago": kday(o["year_ago"]), "note": o.get("note")})
    follow.sort(key=lambda r: (-r["same"] / r["n"] if r["n"] else 0, -r["n"]))
    tot = {"same": sum(r["same"] for r in follow), "n": sum(r["n"] for r in follow)}
    return {"up": sorted(up, key=lambda r: r["sort"]), "done": sorted(done, key=lambda r: r["sort"], reverse=True),
            "follow": follow, "tot": tot, "title": conf["hub_title"].format(**tot),
            "asof": max((d["asof"] for d in datas.values() if d), default=None)}


def render_hub(conf, datas, today: date) -> bool:
    from html_common import CSS_PATH, JS_PATH, SITE_BASE, _breadcrumb, _jsonld, make_env
    try:
        from scripts.verify_publish_gate import gate_write
    except ImportError:
        from verify_publish_gate import gate_write
    ctx = hub_context(conf, datas, today)
    if not ctx["up"] and not ctx["done"]:
        return False
    url = f"{SITE_BASE}/earnings/"
    ctx.update({"canonical_url": url, "css_path": CSS_PATH, "js_path": JS_PATH,
                "seo_jsonld": [_jsonld(_breadcrumb([("홈", "/stocks/"), ("실적 발표 일정", "/earnings/")]))]})
    out = OUT_DIR / "index.html"
    blocked = gate_write(out, make_env().get_template("pages/earnings_hub.html").render(**ctx), url)
    if not blocked:
        print(f"[earnings] 일정표 → {out}")
    return not blocked


def date_reminder(events, today: date) -> str:
    """추정일 14일·7일 전인데 아직 '날짜 미정'인 회사 — 공식 날짜를 확인하라는 관리자 알림(평문). 없으면 빈 문자열."""
    due = [ev for ev in events if ev.get("date_status") == "expected"
           and (date.fromisoformat(ev["us_date"]) - today).days in (14, 7)]
    if not due:
        return ""
    return "📅 실적 발표일 확인 필요\n" + "\n".join(f"{ev['name']} — 추정 {ev['us_date']}(미국). 회사 공지가 나왔으면 earnings_events.json을 고쳐 주세요." for ev in due)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="기준 날짜(KST), 없으면 오늘")
    ap.add_argument("--render-only", action="store_true")
    a = ap.parse_args()
    today = date.fromisoformat(a.date) if a.date else datetime.now(KST).date()
    conf = json.loads(CONFIG.read_text(encoding="utf-8"))
    events = conf["events"]
    rows, ok, datas = [], False, {}
    for ev in events:
        path = OUT_DIR / ev["id"] / "data.json"
        prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if a.render_only:
            data = prev
        else:
            try:
                data = collect(ev, today, prev)
            except Exception as e:
                print(f"[earnings] {ev['name']} 수집 실패 — 직전 파일을 둔다: {e}", file=sys.stderr)
                data = prev
        if not data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        datas[ev["id"]] = data
        ok = render(ev, data, today) or ok
        row = home_row(ev, data, today)
        if row:
            rows.append(row)
    try:                                      # 일정표가 실패해도 회사 페이지·홈 줄은 그대로 쓴다
        render_hub(conf, datas, today)
    except Exception as e:
        print(f"[earnings] 일정표 실패 — 직전 페이지를 둔다: {e}", file=sys.stderr)
    msg = date_reminder(events, today)
    if msg and not a.render_only and datetime.now(KST).hour < 12:     # 하루 두 번 돌아서 아침에만 알린다
        try:
            from send_telegram import send_admin_alert
            send_admin_alert(msg)
        except Exception as e:
            print(f"[earnings] 관리자 알림 실패: {e}", file=sys.stderr)
    HOME_FILE.parent.mkdir(parents=True, exist_ok=True)
    HOME_FILE.write_text(json.dumps({"asof": today.isoformat(), "rows": sorted(rows, key=lambda r: r["kr_day"])},
                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
