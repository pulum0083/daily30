# 지수 선물 만기 주간 — 지금 값은 새 월물, 전일 종가는 옛 월물이라 등락이 부풀던 사고(2026-12-14~22) 회귀 테스트
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import price_quotes as pq  # noqa: E402

TZ = "America/New_York"


def _s(rows):
    return pd.Series([v for _, v in rows], index=pd.DatetimeIndex([pd.Timestamp(d, tz=TZ) for d, _ in rows]))


def test_contract_symbol_from_vendor_name():
    assert pq._index_future_contract("ES=F", "E-Mini S&P 500 Mar 27") == "ESH27.CME"
    assert pq._index_future_contract("NQ=F", "Nasdaq 100 Jun 27") == "NQM27.CME"
    assert pq._index_future_contract("YM=F", "Mini Dow Jones Indus.-$5 Dec 26") == "YMZ26.CBT"


def test_contract_symbol_none_when_unknown():
    assert pq._index_future_contract("ES=F", "E-Mini S&P 500") is None
    assert pq._index_future_contract("ES=F", None) is None
    assert pq._index_future_contract("CL=F", "Crude Oil Feb 27") is None
    assert pq._index_future_contract("NVDA", "NVIDIA Corporation Mar 27") is None


def test_real_incident_uses_same_contract_close(monkeypatch):
    """12/22 07:26 — NQ 28,171을 옛 월물 만기 정산가 27,370.68과 비교해 +2.92%. 같은 월물(3월) 금요일 종가면 +0.19%."""
    monkeypatch.setattr(pq, "_vendor_short_name", lambda t: "Nasdaq 100 Mar 27")
    march = _s([("2026-12-17", 27668.0), ("2026-12-18", 28118.25), ("2026-12-21", 28171.0)])
    asked = []
    monkeypatch.setattr(pq, "_yf_history", lambda t, **k: asked.append(t) or pd.DataFrame({"Close": march}))
    prev = pq._index_future_prev_close("NQ=F", 28171.0)
    assert asked == ["NQH27.CME"]
    assert prev == 28118.25
    assert round((28171.0 / prev - 1) * 100, 2) == 0.19


def test_falls_back_when_contract_history_missing(monkeypatch):
    monkeypatch.setattr(pq, "_vendor_short_name", lambda t: "Nasdaq 100 Mar 27")
    monkeypatch.setattr(pq, "_yf_history", lambda t, **k: pd.DataFrame())
    assert pq._index_future_prev_close("NQ=F", 28171.0) is None


def test_other_tickers_do_not_query(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("조회하면 안 된다")
    monkeypatch.setattr(pq, "_vendor_short_name", boom)
    monkeypatch.setattr(pq, "_yf_history", boom)
    assert pq._index_future_prev_close("NVDA", 140.0) is None
    assert pq._index_future_prev_close("CL=F", 81.0) is None
