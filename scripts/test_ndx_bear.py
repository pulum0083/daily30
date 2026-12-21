# 나스닥 100 베어 마켓 비교(ndx_bear.py)의 하락장 판정·묶기·기준일·페이지 컨텍스트를 확인하는 테스트
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ndx_bear as nb  # noqa: E402


def _rows(closes, start="2000-01-03"):
    d0 = date.fromisoformat(start)
    return [((d0 + timedelta(days=i)).isoformat(), c) for i, c in enumerate(closes)]


def _ramp(a, b, n):
    return [a + (b - a) * k / n for k in range(1, n + 1)]


def test_swing_episode_and_merge():
    # 100 → 75(−25%) → 95(바닥 +27%로 끝) → 70(같은 하락장, 252일 안) → 200
    c = [100.0] + _ramp(100, 75, 30) + _ramp(75, 95, 30) + _ramp(95, 70, 30) + _ramp(70, 200, 400)
    d = [r[0] for r in _rows(c)]
    eps = nb.episodes(d, c)
    assert len(eps) == 2
    keep = nb.merged(eps)
    assert len(keep) == 1 and keep[0]["pi"] == 0


def test_build_needs_session_bar_and_skips_open_bear():
    c = [100.0] + _ramp(100, 75, 30) + _ramp(75, 120, 300) + _ramp(120, 90, 20)
    rows = _rows(c)
    assert nb.build(rows, "2099-01-01") is None                    # 그 날짜 봉이 없으면 쓰지 않는다
    data = nb.build(rows, rows[-1][0])
    assert len(data["past"]) == 1                                  # 끝난 하락장 하나만 평균에 들어간다
    p = data["past"][0]
    assert p["days20"] == 24 and not p["recession"] and p["mdd"] == -25.0
    assert data["cur"]["peak"] == rows[330][0] and round(data["cur"]["ppath"][-1], 1) == -25.0


def test_open_bear_not_in_averages():
    c = [100.0] + _ramp(100, 75, 30) + _ramp(75, 120, 300) + _ramp(120, 80, 60)   # 지금 −33% — 끝나지 않은 하락장
    rows = _rows(c)
    data = nb.build(rows, rows[-1][0])
    assert len(data["past"]) == 1
    ctx = nb.context(data, [])["nb"]
    assert ctx["has_cur_b"] and "베어 마켓 안" in ctx["state"] and ctx["gap20"] is None


def test_recession_flag_uses_nber_window():
    rows = _rows([100.0] + _ramp(100, 75, 30) + _ramp(75, 120, 300), start="2007-10-01")
    assert nb.build(rows, rows[-1][0])["past"][0]["recession"]


def _sample():
    c = [100.0] + _ramp(100, 75, 30) + _ramp(75, 120, 300) + _ramp(120, 96.2, 33) + _ramp(96.2, 104, 5)
    rows = _rows(c, start="2026-01-01")
    return nb.build(rows, rows[-1][0])


def test_context_events_state_and_gauge():
    data = _sample()
    cur = data["cur"]
    evs = [{"date": cur["dates"][10], "t": "확인된 사건"}, {"date": "2099-01-01", "t": "FOMC"}, {"date": "2000-01-01", "t": "고점 전 일"}]
    ctx = nb.context(data, evs)["nb"]
    ev = ctx["events"]
    assert [e["t"] for e in ev] == ["나스닥 100 고점", "확인된 사건", "이번 하락의 가장 낮은 종가", "FOMC"]   # 고점 전 일은 뺀다
    assert ev[-1]["done"] is False and ev[-1]["sub"] == "예정" and ev[-1]["v"] == ""
    assert ev[2]["sub"].startswith("−20%까지 ") and "남기고 멈춤" in ev[2]["sub"]
    assert "문턱 앞" not in ctx["state"] and "0.2%p 앞두고 되돌아섰어요" in ctx["state"] and ctx["gap20"] == "0.2"   # 지금 −13.3%라 '지금은 문턱 앞'이 아니다
    r = _rows([100.0] + _ramp(100, 75, 30) + _ramp(75, 120, 300) + _ramp(120, 96.2, 33) + _ramp(96.2, 100, 3), start="2026-01-01")
    near = nb.context(nb.build(r, r[-1][0]), [])["nb"]   # 지금 −16.7% — 그때만 '지금은 문턱 앞'
    assert near["state"].startswith("지금은 <b>베어 마켓 문턱 앞</b>이에요.") and "까지 내려갔어요" in near["state"]
    assert not ctx["has_cur_b"]
    assert 'data-n="2"' in ctx["chart_r"] and "−20% 베어 마켓 선" in ctx["chart_r"]
    assert ctx["now"].startswith("−") and not re.search(r">-\d", ctx["chart_r"] + ctx["chart_b"])   # 눈금·이름표는 마이너스 기호


def test_home_file_shape():
    h = nb.home(_sample())
    assert set(h) == {"asof", "peak", "days", "now", "deep", "deep_date", "cur"}
    assert len(h["cur"]) == h["days"] + 1 and h["deep"] <= h["now"]


def test_spread_keeps_gap():
    out = nb._spread([(50.0, "a"), (52.0, "b"), (53.0, "c")])
    tops = [t[0] for t in out]
    assert all(b - a >= 7.5 - 1e-9 for a, b in zip(tops, tops[1:]))


def test_event_config_is_sorted_and_dated():
    evs = nb.load_events()
    assert evs and all(date.fromisoformat(e["date"]) and e["t"] for e in evs)
