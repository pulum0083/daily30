# 밤사이 한국 주식 선물 예측(§103) — 네 개가 다 있을 때만 쓰고, 없으면 미국장 식으로 돌아가는지
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import hl_signals as hs  # noqa: E402
import leading_signal as ls  # noqa: E402
import sections_kospi as sk  # noqa: E402

KST = timezone(timedelta(hours=9))
UP_US = {"market_data_js": {"sox": {"chg": 2.0}, "nasdaq": {"chg": 1.0}}, "ewy": {"change_pct": 1.0}}
DOWN = {"KR200": -0.5, "SMSN": -0.9, "SKHX": -0.8, "EWY": -0.3}


def _latest(moves):
    return {**UP_US, "night_futures": {"moves": moves}}


def test_night_futures_decide_direction_over_us():
    p = ls.compute_prior(_latest(DOWN))
    assert (p["source"], p["direction"], p["up_pct"], p["night_avg"]) == ("night", "하락", 33, -0.62)
    assert p["base_up_pct"] > 55                                    # 미국장 식은 상승이었다 — 비교 기록으로 남는다
    assert ls.prior_side(p) == "하락" and ls.direction_breaks_prior(p, "상승 우위")


def test_falls_back_when_any_future_missing_or_broken():
    base = ls.compute_prior(UP_US)
    for moves in ({}, {k: v for k, v in DOWN.items() if k != "SKHX"}, {**DOWN, "EWY": None}, {**DOWN, "KR200": -80.0}):
        p = ls.compute_prior(_latest(moves))
        assert p["source"] == "us" and p["up_pct"] == base["up_pct"] and p["direction"] == base["direction"]


def test_near_zero_is_left_to_ai():
    p = ls.compute_prior(_latest(dict.fromkeys(ls.NIGHT_COINS, 0.1)))
    assert 45 < p["up_pct"] < 55 and p["direction"] == "중립" and ls.prior_side(p) is None


def test_coefficients_match_measured_file():
    d = json.loads((Path(ls.__file__).parent / "config" / "kospi_night_prior.json").read_text(encoding="utf-8"))
    assert (d["a"], d["b"]) == (ls.NIGHT_A, ls.NIGHT_B)


def test_prompt_names_direction_and_forbids_stock_style_numbers():
    text = ls.format_prior_for_prompt(ls.compute_prior(_latest(DOWN)))
    assert "하락 우위" in text and "-0.62%" in text and "네 개 평균만" in text


def test_rerun_after_open_does_not_use_todays_session(monkeypatch):
    """10시에 다시 돌려도 08:00까지의 봉만 요청한다 — 오늘 시초가를 보고 시초가를 맞히지 않는다."""
    monkeypatch.setattr(hs, "prev_kospi_session", lambda d: date(2026, 12, 21))
    ends = []

    def fetch(coin, s, e):
        ends.append(e)
        t = lambda h, m, d: datetime(2026, 12, d, h, m, tzinfo=KST).timestamp() * 1000
        return [{"t": t(15, 15, 21), "c": "100"}, {"t": t(7, 45, 22), "c": "99"}, {"t": t(9, 45, 22), "c": "120"}]
    moves = hs.collect(date(2026, 12, 22), datetime(2026, 12, 22, 10, 0, tzinfo=KST).timestamp(), fetch)
    assert set(moves.values()) == {-1.0} and max(ends) == int(datetime(2026, 12, 22, 8, 0, tzinfo=KST).timestamp() * 1000)


def test_only_todays_latest_file_gets_values(tmp_path, monkeypatch):
    f = tmp_path / "latest_kospi.json"
    monkeypatch.setattr(hs, "LATEST", f)
    now = datetime(2026, 12, 23, 7, 26, tzinfo=KST)
    f.write_text(json.dumps({"generated_at": "2026-12-22T07:25:00+09:00"}))
    assert hs.put_into_latest(DOWN, now) is False and "night_futures" not in json.loads(f.read_text())
    f.write_text(json.dumps({"generated_at": "2026-12-23T07:25:00+09:00"}))
    assert hs.put_into_latest(DOWN, now) is True and ls.night_moves(json.loads(f.read_text())) == DOWN


def test_summary_card_shows_what_decided():
    a = {}
    ctx = sk.build_prior_signals(a, {**_latest(DOWN), "generated_at": "2026-12-23T07:26:00+09:00"}, "2026-12-23")
    assert ctx["prior_sig_night"] and [r["name"] for r in ctx["prior_sig"]] == ["코스피200", "삼성전자", "SK하이닉스", "한국 ETF(EWY)"]
    assert sk.build_prior_signals(a, {}, "2026-12-23") == ctx       # 스냅샷에서 그대로 되살아난다
