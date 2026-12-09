# 미국 브리핑 '정규장 전 흐름' — 직전 정규장 종가부터 지금까지를 오버나이트(18:00 KST까지)·프리마켓(18:00~지금)으로 나눈다
"""
python3 scripts/us_premarket_flow.py --date YYYY-MM-DD   # → data/us_premarket_flow.json (us-briefing 잡, fetch_data 다음)

미국 23시간 거래(2026-12-06 21:00 ET 시작)로 한국 낮(11:00~18:00 KST)에 개별 종목이 거래된다. 계획 docs/plans/2026-11-30-us-23h-signals/.
- 지금 가격·직전 정규장 종가 대비 등락(합계)은 fetch_data가 잡은 값(data/latest_us.json)을 그대로 쓴다 — 같은 페이지 맨 위
  '지금 프리마켓' 띠와 숫자가 갈리지 않게(§30). fetch_data에 없는 종목만 야후에서 직접 계산한다.
- 나누는 점은 그날 04:00 ET(겨울 18:00 KST) 전 마지막 체결 봉. 그 봉이 없으면 그 종목 줄을 뺀다(§0 — 다른 시각 값으로 채우지 않는다).
  개별 종목은 로빈후드 공개 5분봉(`marketdata/historicals`, bounds=24_5 — 오버나이트 세션 봉이 있다, 체결 없는 봉은 interpolated라 뺀다),
  지수 선물은 야후 1분봉(원래 거의 24시간). 야후·네이버 1분봉엔 개별 종목 오버나이트 봉이 없다(2026-12-07 첫 세션 실측).
- 오버나이트 칸 = 직전 정규장 종가 → 04:00 ET(애프터장 포함), 프리마켓 칸 = 합계 − 오버나이트 칸(두 칸을 더하면 합계).
- 한 줄 요약은 메모리(MU·SNDK) 두 칸 부호로 고르는 고정 문구다(LLM 없음).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

OUT = ROOT / "data" / "us_premarket_flow.json"
MARKET = ROOT / "data" / "latest_us.json"
ET = ZoneInfo("America/New_York")
KST = timezone(timedelta(hours=9))
FLAT = 0.1                      # 이 안쪽은 보합(%p)
MAX_PCT = 25                    # 연장시간대 ±25% 가드(§79)

# (묶음, 야후 심볼, 표시 이름, 보조 이름, fetch_data 위치)
ROWS = [
    ("지수 선물", "ES=F", "S&P500", "선물", ("futures", "sp500_fut")),
    ("지수 선물", "NQ=F", "나스닥", "선물", ("futures", "nasdaq_fut")),
    ("지수 선물", "YM=F", "다우", "선물", ("futures", "dow_fut")),
    ("메모리·AI 칩", "MU", "MU", "마이크론", ("cand", "MU")),
    ("메모리·AI 칩", "SNDK", "SNDK", "샌디스크", None),
    ("메모리·AI 칩", "NVDA", "NVDA", "엔비디아", ("cand", "NVDA")),
    ("메모리·AI 칩", "AMD", "AMD", "", ("cand", "AMD")),
    ("메모리·AI 칩", "AVGO", "AVGO", "브로드컴", ("cand", "AVGO")),
    ("빅테크", "AAPL", "AAPL", "애플", ("cand", "AAPL")),
    ("빅테크", "MSFT", "MSFT", "마이크로소프트", ("cand", "MSFT")),
    ("빅테크", "AMZN", "AMZN", "아마존", ("cand", "AMZN")),
    ("빅테크", "META", "META", "메타", ("cand", "META")),
    ("빅테크", "GOOGL", "GOOGL", "알파벳", ("cand", "GOOGL")),
]
MEMORY = ("MU", "SNDK")


def cut_time(d: date) -> datetime:
    """오버나이트·프리마켓 경계 — 그날 04:00 ET(겨울 18:00 KST, 서머타임 17:00 KST)."""
    return datetime.combine(d, time(4, 0), ET)


def session_start(d: date) -> datetime:
    """그날(ET) 오버나이트 세션 시작 — 전날 20:00 ET(휴식 20:00~21:00 포함, 일요일 밤 시작 주는 21:00부터 체결)."""
    return datetime.combine(d - timedelta(days=1), time(20, 0), ET)


def price_at(bars, cut: datetime, start: datetime):
    """[start, cut] 사이 마지막 체결가. 없으면 None."""
    best = None
    for ts, px in bars:
        if start.timestamp() <= ts <= cut.timestamp() and px is not None:
            best = px
    return best


def split_row(base, now_pct, cut_px):
    """합계(now_pct)와 경계 가격으로 두 칸을 나눈다. 하나라도 없거나 가드에 걸리면 None."""
    if not base or base <= 0 or now_pct is None or cut_px is None:
        return None
    ovn = (cut_px / base - 1) * 100
    if abs(ovn) > MAX_PCT or abs(now_pct) > MAX_PCT:
        return None
    return {"ovn": round(ovn, 2), "pre": round(now_pct - ovn, 2), "tot": round(now_pct, 2)}


def _dir(v):
    return 0 if v is None or abs(v) < FLAT else (1 if v > 0 else -1)


def sum_line(rows):
    """메모리(MU·SNDK) 평균 두 칸으로 고르는 한 줄. 두 종목이 다 있을 때만."""
    mem = [r for r in rows if r["sym"] in MEMORY]
    if len(mem) < len(MEMORY):
        return ""
    o = sum(r["ovn"] for r in mem) / len(mem)
    p = sum(r["pre"] for r in mem) / len(mem)
    t = o + p
    do, dp = _dir(o), _dir(p)
    if do > 0 and dp > 0:
        return "한국 낮 동안 메모리가 먼저 오르고, 프리마켓에서 더 붙었어요."
    if do < 0 and dp < 0:
        return "한국 낮 동안 밀린 메모리가 프리마켓에서 더 밀렸어요."
    if do > 0 and dp < 0:
        return ("한국 낮 동안 메모리는 조금 올랐지만, 프리마켓에서 반납하고 더 밀렸어요." if t < 0
                else "한국 낮 동안 오른 메모리가 프리마켓에서 일부 반납했어요.")
    if do < 0 and dp > 0:
        return ("한국 낮 동안 밀린 메모리가 프리마켓에서 되돌려 올랐어요." if t > 0
                else "한국 낮 동안 밀린 메모리가 프리마켓에서 일부 되찾았어요.")
    if do == 0 and dp != 0:
        return "한국 낮 동안 메모리는 거의 그대로였고, 프리마켓에서 " + ("올랐어요." if dp > 0 else "밀렸어요.")
    if do != 0 and dp == 0:
        return "한국 낮 동안 메모리가 " + ("올랐고" if do > 0 else "밀렸고") + ", 프리마켓에선 거의 그대로예요."
    return "한국 낮 동안에도, 프리마켓에서도 메모리는 거의 그대로예요."


def build(market: dict, bars_by_sym: dict, yahoo_now: dict, d: date, asof: str) -> dict | None:
    """market: fetch_data 결과, bars_by_sym: {심볼: [(epoch, 가격), ...]}, yahoo_now: fetch_data에 없는 종목의 (기준가, 지금가)."""
    cut, start = cut_time(d), session_start(d)
    cands = {c.get("ticker"): c for c in (market.get("us_candidates") or []) if isinstance(c, dict)}
    rows = []
    for grp, sym, name, sub, src in ROWS:
        now_pct = base = None
        if src and src[0] == "futures":
            f = (market.get("futures") or {}).get(src[1]) or {}
            px, pct = f.get("price", f.get("base")), f.get("change_pct", f.get("chg"))
        elif src:
            c = cands.get(src[1]) or {}
            px, pct = c.get("price"), c.get("change_pct")
        else:
            px = pct = None
            b, n = yahoo_now.get(sym, (None, None))
            if b and n:
                px, pct = n, (n / b - 1) * 100
        if isinstance(px, (int, float)) and isinstance(pct, (int, float)) and pct > -100:
            now_pct, base = float(pct), float(px) / (1 + float(pct) / 100)
        sp = split_row(base, now_pct, price_at(bars_by_sym.get(sym) or [], cut, start))
        if sp:
            rows.append({"g": grp, "sym": sym, "t": name, "k": sub, **sp})
    if len(rows) < 4:
        return None
    cut_kst = cut.astimezone(KST).strftime("%H:%M")
    return {"date": d.isoformat(), "asof": asof, "cut": cut_kst, "rows": rows, "sum": sum_line(rows)}


# ---------------------------------------------------------------- 원천(야후)

def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.loads(urllib.request.urlopen(req, timeout=20).read())


def yahoo_bars(sym):
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2d&interval=1m&includePrePost=true")["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return [(t, c) for t, c in zip(r.get("timestamp") or [], q.get("close") or []) if c is not None]


def robinhood_bars(syms):
    """로빈후드 공개 5분봉 — {심볼: [(봉 끝 epoch, 종가), ...]}, 체결이 없는 봉(interpolated)은 뺀다.
    봉 시각은 시작 시각이라 끝(+5분)으로 바꿔 '그 시각까지의 마지막 체결가'로 쓴다. 공식 API가 아니라 막히면 빈 dict(그 줄들이 빠진다)."""
    url = ("https://api.robinhood.com/marketdata/historicals/?symbols=" + ",".join(syms)
           + "&interval=5minute&span=day&bounds=24_5")
    out = {}
    for r in _get(url).get("results") or []:
        if not r:
            continue
        bars = []
        for b in r.get("historicals") or []:
            if b.get("interpolated"):
                continue
            t = datetime.fromisoformat(b["begins_at"].replace("Z", "+00:00")).timestamp() + 300
            bars.append((t, float(b["close_price"])))
        out[r["symbol"]] = bars
    return out


def yahoo_base_now(sym, prev_session: date):
    """fetch_data에 없는 종목 — 직전 정규장 일봉 종가와 지금(마지막 1분봉)."""
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=10d&interval=1d")["chart"]["result"][0]
    base = None
    for t, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0].get("close") or []):
        if c is not None and datetime.fromtimestamp(t, ET).date() == prev_session:
            base = c
    bars = yahoo_bars(sym)
    return base, (bars[-1][1] if bars else None)


def load(d: str):
    """그날(KST) 흐름 파일 — 날짜가 다르거나 없으면 None(다른 날 표로 판정하지 않는다, §45)."""
    try:
        f = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return f if isinstance(f, dict) and f.get("date") == d and f.get("rows") else None


def directive(flow) -> str:
    """분석 프롬프트에 두 구간을 나눠 준다 — '프리마켓'이 어느 구간인지 섞이지 않게(2026-12-09 점검)."""
    if not flow:
        return ""
    cut = flow.get("cut") or "18:00"
    lines = [f"- {r['k'] or r['t']}({r['t']}): 한국 낮 주간거래 {r['ovn']:+.2f}% → {cut} 뒤 프리마켓 {r['pre']:+.2f}%"
             f" (직전 종가 대비 합계 {r['tot']:+.2f}%)" for r in flow["rows"]]
    return (f"## 정규장 전 흐름 (직전 종가 → 한국 {cut} → 지금 {flow.get('asof', '')})\n" + "\n".join(lines) +
            f"\n'프리마켓에서'는 한국 {cut} 뒤(뉴욕 04:00 뒤) 움직임만 가리킨다. 직전 종가 대비 합계를 말할 땐 '밤사이'라고 쓴다"
            " — 같은 페이지 '정규장 전 흐름' 표가 두 구간을 나눠 보여준다.\n\n")


_PRE_CLAIM = re.compile(r"프리마켓(에서도|에서는|에선|에서)")
_UP = re.compile(r"반등|오르|올랐|상승|강세|뛰|웃")
_DOWN = re.compile(r"내리|내렸|밀리|밀렸|하락|약세|빠지|빠졌|눌리|눌렸|반납")
_SWAP = {"에서도": "밤사이에도", "에서는": "밤사이에는", "에선": "밤사이엔", "에서": "밤사이"}


def _sentence_fix(sent: str, rows) -> str:
    """'프리마켓에서 X가 올랐다'가 표의 프리마켓 칸과는 반대이고 합계와는 맞으면 '밤사이'로 바꾼다."""
    m = _PRE_CLAIM.search(sent)
    if not m:
        return sent
    claim = 1 if _UP.search(sent[m.end():]) else (-1 if _DOWN.search(sent[m.end():]) else 0)
    if not claim:
        return sent
    named = [r for r in rows if r["t"] in sent or (r["k"] and r["k"] in sent)]
    if not named:
        return sent
    pre_opp = sum(1 for r in named if _dir(r["pre"]) == -claim)
    tot_ok = sum(1 for r in named if _dir(r["tot"]) == claim)
    if pre_opp * 3 < len(named) * 2 or tot_ok * 3 < len(named) * 2:
        return sent
    head = re.sub(r"(오늘|지금)\s*$", "", sent[:m.start()])   # '오늘 밤사이'는 어색하다
    return head + _SWAP[m.group(1)] + sent[m.end():]


def fix_premarket_words(analysis: dict, flow, corrections: list) -> int:
    """미국 브리핑 산문의 '프리마켓에서 반등'이 같은 페이지 흐름 표의 프리마켓 칸(18:00 뒤)과 반대면 '밤사이'로 고친다.

    2026-12-08 실사고 — 이슈 1번 "오늘 프리마켓에서는 NVDA·AMD·마이크론 등이 일제히 반등"은 직전 종가 대비로는 맞았지만
    표의 프리마켓 칸은 세 종목 모두 마이너스였다(한국 낮 주간거래에서 오르고 18:00 뒤엔 반납). 숫자는 손대지 않는다.
    """
    if not flow:
        return 0
    rows = [r for r in flow.get("rows") or [] if r.get("g") != "지수 선물"]
    fixed = 0

    def fix(text):
        nonlocal fixed
        if not isinstance(text, str) or "프리마켓" not in text:
            return text
        parts = re.split(r"(?<=[.!?요다])(\s+)", text)
        out = "".join(_sentence_fix(p, rows) for p in parts)
        if out != text:
            fixed += 1
            corrections.append(f"'프리마켓에서' → '밤사이'(흐름 표 프리마켓 칸과 반대): {text[:40]}")
        return out

    tv = analysis.get("todays_view") or {}
    for k in ("view_title", "dek"):
        if k in tv:
            tv[k] = fix(tv[k])
    for it in analysis.get("issues") or []:
        if isinstance(it, dict):
            for k in ("title", "body"):
                if k in it:
                    it[k] = fix(it[k])
    return fixed


def main():
    from session_label import prev_us_session
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="브리핑 날짜(KST), 없으면 오늘")
    a = ap.parse_args()
    d = date.fromisoformat(a.date) if a.date else datetime.now(KST).date()
    try:
        market = json.loads(MARKET.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"[premarket_flow] 시장 데이터 없음 — 섹션 생략: {e}", file=sys.stderr)
        return 1
    if str(market.get("generated_at", ""))[:10] != d.isoformat():
        print(f"[premarket_flow] 시장 데이터 날짜 불일치({market.get('generated_at')}) — 섹션 생략", file=sys.stderr)
        return 1
    prev = prev_us_session(d)
    bars, now = {}, {}
    stocks = [sym for _, sym, _, _, _ in ROWS if "=" not in sym]
    try:
        bars.update(robinhood_bars(stocks))
    except Exception as e:                           # 막히면 종목 줄이 빠지고 선물만 남는다(4줄 미만이면 섹션 생략)
        print(f"[premarket_flow] 로빈후드 5분봉 조회 실패: {e}", file=sys.stderr)
    for _, sym, _, _, src in ROWS:
        try:
            if "=" in sym:
                bars[sym] = yahoo_bars(sym)
            if src is None:
                now[sym] = yahoo_base_now(sym, prev)
        except Exception as e:                       # 한 종목 실패는 그 줄만 빠진다
            print(f"[premarket_flow] {sym} 조회 실패: {e}", file=sys.stderr)
    out = build(market, bars, now, d, datetime.now(KST).strftime("%H:%M"))
    if not out:
        print("[premarket_flow] 18:00 경계 체결가가 있는 종목이 4개 미만 — 섹션 생략", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[premarket_flow] {len(out['rows'])}종목 → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
