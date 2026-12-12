# S&P 500 돌파 관찰 목록 수집기 — 흔들림 줄어든 종목(VCP)의 돌파·기다림·결과(미국 브리핑 섹션, 결정론·LLM 없음)
"""
미국 브리핑(21:15 KST = 미국 프리마켓)에 직전 정규장 종가 기준으로 싣는다(§88). 고르는 규칙과 결과 판정은 vcp_watch.py에 있고,
여기서는 일봉을 받아 넘기고 시장 국면·시가총액·한글 이름을 붙인다.
2026-12-12 사용자 결정으로 쿨라매기(급등 뒤 쉬는 종목) 규칙은 계산까지 지웠다 — 과거 성적이 아무 날 매수보다 나빴다.
되살리려면 그 커밋 이전 git 이력에서 꺼낸다.

출력: data/breakout_watch.json의 "vcp"(gitignore — generate_html이 analysis에 넣어 스냅샷에 남는다, §45).
직전 정규장 봉이 없거나 종목이 450개 밑이면 파일을 쓰지 않고 실패한다 — 섹션만 빠진다(§0).
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

KST = ZoneInfo("Asia/Seoul")
ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "data" / "breakout_watch.json"
MIN_VALID = 450
MAX_WAIT = 6
MAX_TRACK = 10


def fill_of(r: dict) -> float:
    """손절선(0)에서 기준선(1)까지 지금 가격의 위치 — 화면 막대와 같은 값."""
    return max(0.0, min(1.0, (r["close"] - r["stop"]) / (r["pivot"] - r["stop"]))) if r["pivot"] > r["stop"] else 0.0


def order_by_cap(result: dict, caps: dict) -> dict:
    """오늘 돌파·결과는 시가총액 큰 순(2026-11-16 사용자 결정), 기다리는 중은 막대가 많이 찬 순(2026-12-12 사용자 결정 —
    과거에 5거래일 안에 기준선을 넘은 비율이 높았던 순). 세운 뒤 개수를 자른다. 시총을 못 읽은 종목은 뒤로, 그 안에선 원래 순서."""
    key = lambda r: -(caps.get(r["t"]) or 0)
    for k in ("today", "wait", "track"):
        for r in result[k]:
            r["cap"] = caps.get(r["t"])
        result[k].sort(key=(lambda r: -fill_of(r)) if k == "wait" else key)
    result["wait_more"] = max(len(result["wait"]) - MAX_WAIT, 0)
    result["wait"] = result["wait"][:MAX_WAIT]
    result["track"] = result["track"][:MAX_TRACK]
    return result


def fetch_caps(tickers: list) -> dict:
    """시가총액(달러) — 야후 fast_info. 못 읽으면 빠진다(sp500_ma200.add_caps와 같은 원천)."""
    import yfinance as yf

    def cap(t):
        try:
            return float(yf.Ticker(t).fast_info["marketCap"])
        except Exception:
            return None
    with ThreadPoolExecutor(8) as ex:
        return {t: c for t, c in zip(tickers, ex.map(cap, tickers)) if c}


def add_names(result: dict, names: dict) -> None:
    """보여줄 종목만 한글 이름을 붙인다(네이버). 못 읽으면 영문 회사명."""
    from fetch_data import _naver_us_basic
    rows = result["today"] + result["wait"] + result["track"]
    tickers = sorted({r["t"] for r in rows})

    def ko(t):
        try:
            d = _naver_us_basic(t.replace("-", "."))
            return (d or {}).get("stockName") or None
        except Exception:
            return None
    with ThreadPoolExecutor(6) as ex:
        got = dict(zip(tickers, ex.map(ko, tickers)))
    for r in rows:
        r["name"] = got.get(r["t"]) or names.get(r["t"], r["t"])


def download(yf, tickers: list):
    """분할·배당 반영 일봉 OHLCV 15개월 — 통째로 빈 종목은 한 번 더 받는다(sp500_ma200.download와 같은 이유).
    거래량은 '쉬는 동안 거래량 마름' 판정에 쓴다."""
    raw = yf.download(tickers, period="15mo", interval="1d", auto_adjust=True, progress=False, threads=True)
    O, H, L, C, V = (raw[k] for k in ("Open", "High", "Low", "Close", "Volume"))
    miss = [t for t in tickers if t not in C.columns or C[t].isna().all()]
    if miss:
        print(f"[breakout_watch] 빈 종목 {len(miss)}개 다시 받기: {', '.join(miss[:10])}", file=sys.stderr)
        try:
            again = yf.download(miss, period="15mo", interval="1d", auto_adjust=True, progress=False, threads=False)
            for t in miss:
                for frame, key in ((O, "Open"), (H, "High"), (L, "Low"), (C, "Close"), (V, "Volume")):
                    col = again[key]
                    s = col[t] if hasattr(col, "columns") and t in col.columns else (col if len(miss) == 1 else None)
                    if s is not None and not s.isna().all():
                        frame[t] = s
        except Exception as e:
            print(f"[breakout_watch] 다시 받기 실패({e})", file=sys.stderr)
    return O, H, L, C, V


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="브리핑 날짜(KST, 기본 오늘)")
    args = ap.parse_args()
    import pandas as pd
    import vcp_watch
    import yfinance as yf
    from session_label import prev_us_session
    from sp500_ma200 import fetch_constituents

    brief = date.fromisoformat(args.date) if args.date else datetime.now(KST).date()
    session = prev_us_session(brief)
    items = fetch_constituents()
    if len(items) < MIN_VALID:
        print(f"[breakout_watch] 구성 종목 {len(items)}개 — 중단", file=sys.stderr)
        return 1
    names = {t: n for t, n, _ in items}
    O, H, L, C, V = download(yf, list(names))
    valid = int(C.loc[pd.Timestamp(session)].notna().sum()) if pd.Timestamp(session) in C.index else 0
    vcp = vcp_watch.compute(O, H, L, C, V, session) if valid >= MIN_VALID else None
    if vcp is None:
        last = C.index[-1].date() if len(C) else None
        print(f"[breakout_watch] 계산 불가(직전 정규장 {session}, 마지막 봉 {last}, 종목 {valid}개) — 파일을 쓰지 않는다", file=sys.stderr)
        return 1
    try:                                          # 지금 시장 국면(SPY) — 실패하면 그 줄만 빠진다
        spy = yf.download("SPY", period="15mo", interval="1d", auto_adjust=True, progress=False)["Close"].squeeze()
        vcp["market"] = vcp_watch.market_state(spy, session)
    except Exception as e:
        print(f"[breakout_watch] SPY 국면 계산 실패({e}) — 그 줄 없이 쓴다", file=sys.stderr)
    order_by_cap(vcp, fetch_caps(sorted({r["t"] for k in ("today", "wait", "track") for r in vcp[k]})))
    add_names(vcp, names)
    result = {"asof": vcp["asof"], "n": valid, "vcp": vcp, "date": brief.isoformat()}
    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[breakout_watch] {vcp['asof']} 돌파 {[r['t'] for r in vcp['today']]} · 기다림 {[r['t'] for r in vcp['wait']]}"
          f"(+{vcp['wait_more']}) · 결과 {len(vcp['track'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
