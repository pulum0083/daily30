# 미국 브리핑 '정규장 전 흐름' — 18:00 KST 경계 나누기·한 줄 요약·시간 띠·스냅샷/날짜 규칙
import sys
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import us_premarket_flow as pf  # noqa: E402
import sections_us  # noqa: E402

ET = ZoneInfo("America/New_York")
D = date(2026, 12, 8)          # 화요일(한국) — 오버나이트 12/7 21:00 ET ~ 12/8 04:00 ET


def ts(day, h, m=0):
    return datetime.combine(day, time(h, m), ET).timestamp()


def test_경계는_04시_ET_마지막_체결가이고_세션_밖은_안_쓴다():
    bars = [(ts(date(2026, 12, 7), 19, 50), 90.0),       # 전날 애프터장 — 세션 시작(20:00 ET) 전
            (ts(date(2026, 12, 7), 22, 0), 101.0),
            (ts(D, 3, 59), 102.0), (ts(D, 4, 1), 105.0)]
    assert pf.price_at(bars, pf.cut_time(D), pf.session_start(D)) == 102.0
    assert pf.price_at(bars[:1], pf.cut_time(D), pf.session_start(D)) is None
    assert pf.cut_time(D).astimezone(ZoneInfo("Asia/Seoul")).strftime("%H:%M") == "18:00"     # 겨울
    assert pf.cut_time(date(2026, 7, 8)).astimezone(ZoneInfo("Asia/Seoul")).strftime("%H:%M") == "17:00"   # 서머타임


def test_두_칸을_더하면_합계_가드에_걸리면_줄을_뺀다():
    sp = pf.split_row(100.0, -1.09, 99.65)
    assert sp == {"ovn": -0.35, "pre": -0.74, "tot": -1.09}
    assert pf.split_row(100.0, -1.0, None) is None              # 경계 체결가가 없으면 그 줄을 뺀다
    assert pf.split_row(100.0, -1.0, 60.0) is None              # ±25% 가드(§79)


def _rows(mu, sndk):
    return [{"sym": "MU", "ovn": mu[0], "pre": mu[1]}, {"sym": "SNDK", "ovn": sndk[0], "pre": sndk[1]}]


def test_한_줄_요약은_메모리_두_칸_부호로():
    assert pf.sum_line(_rows((0.8, -1.95), (1.1, -2.4))) == "한국 낮 동안 메모리는 조금 올랐지만, 프리마켓에서 반납하고 더 밀렸어요."
    assert pf.sum_line(_rows((0.8, 0.5), (1.1, 0.4))) == "한국 낮 동안 메모리가 먼저 오르고, 프리마켓에서 더 붙었어요."
    assert pf.sum_line(_rows((1.0, -0.3), (1.2, -0.4))) == "한국 낮 동안 오른 메모리가 프리마켓에서 일부 반납했어요."
    assert pf.sum_line(_rows((-1.0, 1.5), (-1.2, 1.4))) == "한국 낮 동안 밀린 메모리가 프리마켓에서 되돌려 올랐어요."
    assert pf.sum_line(_rows((-1.0, 0.05), (-1.2, 0.0))) == "한국 낮 동안 메모리가 밀렸고, 프리마켓에선 거의 그대로예요."
    assert pf.sum_line([{"sym": "MU", "ovn": 1, "pre": 1}]) == ""            # 두 종목이 다 있어야


def test_build는_fetch_data_합계를_그대로_쓰고_없는_종목은_야후로():
    market = {"futures": {"sp500_fut": {"price": 98.91, "change_pct": -1.09}, "nasdaq_fut": {"base": 100, "chg": 0.5},
                          "dow_fut": {}},
              "us_candidates": [{"ticker": t, "price": 99.0, "change_pct": -1.0} for t in ("MU", "NVDA", "AMD")]}
    cut = ts(D, 3, 0)
    bars = {"ES=F": [(cut, 99.65)], "NQ=F": [(cut, 99.6)], "MU": [(cut, 100.5)], "NVDA": [(cut, 99.5)],
            "AMD": [], "SNDK": [(cut, 51.0)]}
    out = pf.build(market, bars, {"SNDK": (50.0, 50.5)}, D, "21:16")
    by = {r["sym"]: r for r in out["rows"]}
    assert by["ES=F"]["tot"] == -1.09 and by["ES=F"]["ovn"] == -0.35 and by["ES=F"]["pre"] == -0.74
    assert by["SNDK"] == {**by["SNDK"], "ovn": 2.0, "pre": -1.0, "tot": 1.0}
    assert "AMD" not in by and "YM=F" not in by                 # 경계 체결가 없음·fetch_data 값 없음 → 줄 없음
    assert out["cut"] == "18:00" and out["date"] == "2026-12-08"
    assert pf.build(market, {}, {}, D, "21:16") is None          # 4줄 미만이면 섹션 생략


def test_시간_띠는_세션_칸과_월요일_쉼():
    tl = sections_us._flow_timeline("2026-12-08", "21:15")
    assert [s["k"] for s in tl["segs"]] == ["aft", "rest", "ovn", "pre"]
    assert [a["t"] for a in tl["ax"]] == ["06:00", "11:00", "18:00"]
    assert abs(sum(s["w"] for s in tl["segs"]) - 100) < 0.05
    assert [s["k"] for s in sections_us._flow_timeline("2026-12-07", "21:15")["segs"]][:2] == ["rest", "rest"]
    assert sections_us._flow_timeline("2026-12-08", "17:30") is None       # 경계 전이면 띠 없음


def test_섹션은_스냅샷_우선_날짜가_다르면_뺀다(tmp_path, monkeypatch):
    rows = [{"g": "지수 선물", "sym": s, "t": s, "k": "", "ovn": 0.1, "pre": 0.2, "tot": 0.3} for s in ("A", "B", "C", "D")]
    snap = {"us_premarket_flow": {"date": "2026-12-08", "asof": "21:16", "cut": "18:00", "rows": rows, "sum": "x"}}
    out = sections_us.build_premarket_flow(snap, "2026-12-08")
    assert out["pmf"]["groups"][0]["g"] == "지수 선물" and len(out["pmf"]["groups"][0]["rows"]) == 4
    monkeypatch.setattr(sections_us, "DATA_DIR", tmp_path)
    (tmp_path / "us_premarket_flow.json").write_text('{"date": "2026-12-05", "rows": []}', encoding="utf-8")
    assert sections_us.build_premarket_flow({}, "2026-12-08") == {}


# ── '프리마켓에서 반등'이 흐름 표 프리마켓 칸과 반대일 때(2026-12-08 실사고) ──
FLOW_1208 = {"date": "2026-12-08", "asof": "21:16", "cut": "18:00", "rows": [
    {"g": "지수 선물", "sym": "NQ=F", "t": "나스닥", "k": "선물", "ovn": 0.81, "pre": -0.17, "tot": 0.64},
    {"g": "메모리·AI 칩", "sym": "MU", "t": "MU", "k": "마이크론", "ovn": 2.45, "pre": -0.56, "tot": 1.89},
    {"g": "메모리·AI 칩", "sym": "NVDA", "t": "NVDA", "k": "엔비디아", "ovn": 1.85, "pre": -0.18, "tot": 1.67},
    {"g": "메모리·AI 칩", "sym": "AMD", "t": "AMD", "k": "", "ovn": 3.24, "pre": -0.87, "tot": 2.37},
    {"g": "빅테크", "sym": "META", "t": "META", "k": "메타", "ovn": 0.85, "pre": 0.83, "tot": 1.67}]}


def _fix(text, flow=FLOW_1208):
    a = {"issues": [{"title": "t", "body": text}]}
    corr = []
    pf.fix_premarket_words(a, flow, corr)
    return a["issues"][0]["body"], corr


def test_premarket_rebound_opposite_to_pre_column_becomes_overnight():
    body, corr = _fix("직전 정규장에서 반도체가 크게 밀렸는데 오늘 프리마켓에서는 NVDA·AMD·마이크론 등이 일제히 반등을 시도하고 있어요.")
    assert "밀렸는데 밤사이에는 NVDA·AMD·마이크론" in body and corr


def test_premarket_matches_pre_column_untouched():
    t = "메타는 프리마켓에서도 오르고 있어요."
    assert _fix(t) == (t, [])


def test_no_flow_or_no_named_ticker_untouched():
    t = "오늘 프리마켓에서는 반도체가 반등하고 있어요."
    assert _fix(t) == (t, [])
    t2 = "오늘 프리마켓에서는 NVDA가 반등하고 있어요."
    assert _fix(t2, None) == (t2, [])


def test_directive_splits_two_sessions():
    txt = pf.directive(FLOW_1208)
    assert "한국 낮 주간거래 +2.45%" in txt and "18:00 뒤 프리마켓 -0.56%" in txt and "밤사이" in txt
    assert pf.directive(None) == ""
