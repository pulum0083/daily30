# 월봉 5개월선 안착 상세 페이지(/stocks/monthly-ma5/)의 달별 명단 모으기와 생략 조건을 확인하는 테스트
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import standalone_pages as sp  # noqa: E402


def _item(code, name):
    strip = [{"m": f"2026{m:02d}", "label": f"{m}월", "close": 100.0 + m, "ma5": 100.0, "gap_pct": float(m),
              "run": m >= 8, "cur": False} for m in range(1, 12)]
    return {"code": code, "name": name, "passed": True, "streak": 4, "run_label": "8월~11월", "last_complete": "202611",
            "month_end_close": 111.0, "month_end_ma5": 100.0, "month_end_gap_pct": 11.0, "now_date": "20261130",
            "now_close": 111.0, "now_gap_pct": 11.0, "fr_chg_3m": 0.03, "strip": strip}


def _snap(root, day, items):
    p = root / day / "kospi"
    p.mkdir(parents=True)
    (p / "analysis_snapshot.json").write_text(json.dumps({"monthly_ma5": {"items": items}}, ensure_ascii=False), encoding="utf-8")


def test_months_first_appearance_newest_first(tmp_path):
    _snap(tmp_path, "2026-11-02", [_item("A", "가"), _item("B", "나")])
    _snap(tmp_path, "2026-11-03", [_item("A", "가")])          # 같은 달 다시 나와도 한 번만
    _snap(tmp_path, "2026-11-04", [])
    _snap(tmp_path, "2026-12-01", [_item("A", "가")])          # 다음 달엔 다시 실린다
    months = sp.ma5_months(tmp_path)
    assert [ym for ym, _ in months] == ["2026-12", "2026-11"]
    assert [x["name"] for x in months[1][1]] == ["가", "나"] and months[1][1][0]["shown"] == "2026-11-02"


def test_context_current_month_and_tabs(tmp_path):
    _snap(tmp_path, "2026-11-02", [_item("A", "가"), _item("B", "나")])
    _snap(tmp_path, "2026-12-01", [_item("A", "가")])
    ctx = sp.ma5_page_context("2026-12-01", tmp_path)["m5"]
    assert ctx["title"] == "석 달 넘게 5개월 평균 위에서 마감한 종목"
    assert ctx["cur"]["names"] == "가" and [t["label"] for t in ctx["tabs"]] == ["12월", "11월"]
    assert ctx["tabs"][1]["stocks"][1]["shown_md"] == "11/2"
    assert ctx["stats"]["win_pct"] is not None
    # 이번 달 명단이 없으면 '이달 명단' 칸은 빠지고 지난 달 탭만 남는다
    assert sp.ma5_page_context("2027-01-04", tmp_path)["m5"]["cur"] is None


def test_no_page_without_entries_or_backtest(tmp_path, monkeypatch):
    assert sp.ma5_page_context("2026-12-01", tmp_path) == {}
    _snap(tmp_path, "2026-12-01", [_item("A", "가")])
    import sections_shared as ss
    monkeypatch.setattr(ss, "MA5_BACKTEST_PATH", tmp_path / "없음.json")
    assert sp.ma5_page_context("2026-12-01", tmp_path) == {}


def test_home_file(tmp_path):
    _snap(tmp_path, "2026-10-26", [_item("C", "다")])
    _snap(tmp_path, "2026-11-02", [_item("A", "가"), _item("B", "나")])
    _snap(tmp_path, "2026-12-01", [_item("A", "가")])
    h = sp.ma5_home(sp.ma5_page_context("2026-12-02", tmp_path), "2026-12-02")
    assert h["label"] == "12월" and h["names"] == ["가"] and h["streak"] == 4 and h["asof"] == "2026-12-02"
    assert [(m["label"], len(m["names"])) for m in h["months"]] == [("12월", 1), ("11월", 2), ("10월", 1)]
