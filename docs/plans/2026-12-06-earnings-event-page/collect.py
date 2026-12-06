# 브로드컴 지난 실적 발표 뒤 브로드컴·한국 반도체·코스피 시초가 반응을 모아 data.json으로 남기는 스크립트
"""python3 collect.py → data.json (시안 HTML이 읽는다)"""

import json
import urllib.request
from datetime import date, datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0"}

# 미국 장 마감 뒤 발표만(2022-05-26은 장 전 발표라 뺐다). 날짜는 미국 날짜.
# EPS는 야후 get_earnings_dates, 2026-09-02는 SEC 8-K(야후가 비워 줬다).
EARNINGS = [
    ("2026-09-02", 3.24, 3.32), ("2026-06-03", 2.40, 2.44), ("2026-03-04", 2.02, 2.05),
    ("2025-12-11", 1.87, 1.95), ("2025-09-04", 1.66, 1.69), ("2025-06-05", 1.57, 1.58),
    ("2025-03-06", 1.51, 1.60), ("2024-12-12", 1.39, 1.42), ("2024-09-05", 1.21, 1.24),
    ("2024-06-12", 1.08, 1.10), ("2024-03-07", 1.04, 1.10), ("2023-12-07", 1.10, 1.11),
]


def yahoo(sym, rng="4y"):
    """{날짜: {open, close}} — 거래소 현지 날짜."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))
    r = r["chart"]["result"][0]
    tz = timezone(timedelta(seconds=r["meta"]["gmtoffset"]))
    q = r["indicators"]["quote"][0]
    out = {}
    for i, t in enumerate(r["timestamp"]):
        if q["close"][i] is None:
            continue
        out[datetime.fromtimestamp(t, tz).date().isoformat()] = {"open": q["open"][i], "close": q["close"][i]}
    return out


def naver_index(code="KOSPI"):
    end = date.today()
    url = (f"https://api.stock.naver.com/chart/domestic/index/{code}/day"
           f"?startDateTime={end - timedelta(days=1500):%Y%m%d}0000&endDateTime={end:%Y%m%d}2359")
    rows = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))
    out = {}
    for r in rows:
        d = r["localDate"]
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = {"open": float(r["openPrice"]), "close": float(r["closePrice"])}
    return out


def after_hours_0700kst(d, regular_close):
    """미국 날짜 d 장 마감 뒤, 한국 시간 07:00(22:00 UTC)에 끝나는 1시간봉 종가 기준 등락(%). 없으면 None.

    07:25 KST 코스피 아침 브리핑 무렵 시장이 본 시간외 반응이다. 야후 1시간봉은 2년치만 준다.
    """
    lo = datetime.fromisoformat(d + "T20:00:00+00:00")
    hi = datetime.fromisoformat(d + "T21:25:00+00:00")
    hits = [c for t, c in HOURLY if lo <= t <= hi]
    return round((hits[-1] / regular_close - 1) * 100, 2) if hits else None


HOURLY = []


def load_hourly():
    url = "https://query1.finance.yahoo.com/v8/finance/chart/AVGO?range=2y&interval=1h&includePrePost=true"
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))["chart"]["result"][0]
    for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if c is not None:
            HOURLY.append((datetime.fromtimestamp(t, timezone.utc), c))


def chg(series, day):
    """day 종가 ÷ 직전 거래일 종가 − 1(%)와 직전 날짜."""
    days = sorted(series)
    i = days.index(day)
    prev = days[i - 1]
    return round((series[day]["close"] / series[prev]["close"] - 1) * 100, 2), prev


def main():
    avgo, hynix, sec, kospi = yahoo("AVGO"), yahoo("000660.KS"), yahoo("005930.KS"), naver_index()
    load_hourly()
    rows = []
    for d, est, act in EARNINGS:
        us_days = sorted(x for x in avgo if x > d)
        kr_days = sorted(x for x in kospi if x > d)          # 발표가 한국 시간 다음 날 새벽 → 그날이 반응일
        us_next, kr = us_days[0], kr_days[0]
        avgo_pct, _ = chg(avgo, us_next)
        kprev = sorted(x for x in kospi if x < kr)[-1]
        gap = round((kospi[kr]["open"] / kospi[kprev]["close"] - 1) * 100, 2)
        rows.append({
            "date": d, "eps_est": est, "eps_act": act,
            "surprise": round((act / est - 1) * 100, 1),
            "avgo_day": us_next, "avgo_pct": avgo_pct,
            "avgo_ah": after_hours_0700kst(d, avgo[d]["close"]),
            "kr_day": kr, "hynix_pct": chg(hynix, kr)[0] if kr in hynix else None,
            "sec_pct": chg(sec, kr)[0] if kr in sec else None,
            "kospi_gap": gap, "kospi_pct": chg(kospi, kr)[0],
        })
    last = sorted(avgo)[-1]
    out = {"asof": last, "avgo_close": round(avgo[last]["close"], 2),
           "avgo_last_pct": chg(avgo, last)[0], "rows": rows}
    json.dump(out, open("data.json", "w"), ensure_ascii=False, indent=1)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
