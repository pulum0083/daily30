# 실적 이벤트 페이지 — 날짜 고정 반응 계산·요약 숫자·발표 뒤 타이틀·타이틀 속 숫자 검증
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import earnings_pages as ep  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def series(pairs):
    return {d: {"open": o, "close": c} for d, o, c in pairs}


DAILY = series([("2026-12-08", 300, 300), ("2026-12-09", 300, 320), ("2026-12-10", 330, 336)])
KOSPI = series([("2026-12-09", 5000, 5000), ("2026-12-10", 5100, 5050)])
HY = series([("2026-12-09", 1000, 1000), ("2026-12-10", 1020, 1030)])
SEC = series([("2026-12-09", 200, 200), ("2026-12-10", 199, 198)])
HOURLY = [(datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc), 321.0),
          (datetime(2026, 12, 9, 21, 0, tzinfo=timezone.utc), 336.0),    # 22:00 UTC(07:00 KST)에 끝나는 봉
          (datetime(2026, 12, 9, 22, 0, tzinfo=timezone.utc), 350.0)]    # 07:25 뒤에 끝나는 봉 — 쓰지 않는다


def test_반응은_그_날짜_값만_쓴다():
    r = ep.reaction("2026-12-09", DAILY, HOURLY, {"hynix": HY, "sec": SEC}, KOSPI)
    assert r["kr_day"] == "2026-12-10" and r["us_next"] == "2026-12-10"
    assert r["ah"] == 5.0                 # 336 ÷ 320
    assert r["next"] == 5.0               # 336 ÷ 320
    assert r["hynix"] == 3.0 and r["sec"] == -1.0
    assert r["kospi_gap"] == 2.0          # 시가 5100 ÷ 전일 종가 5000


def test_아직_안_온_날은_비운다():
    r = ep.reaction("2026-12-10", DAILY, HOURLY, {"hynix": HY, "sec": SEC}, KOSPI)
    assert r["kr_day"] is None and r["hynix"] is None and r["kospi_gap"] is None and r["next"] is None
    assert r["ah"] is None                # 그 날짜 시간외 봉이 없다


def test_요약_숫자():
    rows = [{"eps_est": 1, "eps_act": 2, "next": 12, "ah": 3, "hynix": 1, "kospi_gap": -1},
            {"eps_est": 2, "eps_act": 1, "next": -4, "ah": -2, "hynix": -1, "kospi_gap": -1},
            {"eps_est": 1, "eps_act": 1.5, "next": -11, "ah": None, "hynix": 2, "kospi_gap": 1}]
    st = ep.stats(rows)
    assert (st["n"], st["beat"], st["next_up"], st["next_dn"], st["next_big10"]) == (3, 2, 1, 2, 2)
    assert (st["ah_n"], st["ah_hynix_same"], st["ah_kospi_same"]) == (2, 2, 1)


def test_발표_뒤_타이틀():
    assert ep.post_title("브로드컴", {"ah": None}) is None
    assert ep.post_title("브로드컴", {"ah": 5.2, "hynix": None}) == "브로드컴이 웃었다, 시간외 +5.2%"
    assert ep.post_title("오라클", {"ah": -6.1, "hynix": 1.0}) == "오라클이 미끄러졌다, 시간외 −6.1% — 하이닉스는 거꾸로 +1.0%"
    assert ep.post_title("마이크론", {"ah": 0.4, "hynix": 0.8}) == "마이크론 실적에 시간외는 +0.4%, 덤덤했다 — 하이닉스는 나란히 +0.8%"
    assert ep.josa("엔비디아") == "가" and ep.josa("AMD") == "가"


def test_홈_줄은_반응일_뒤_3일까지():
    ev = {"id": "x", "name": "브로드컴", "us_date": "2026-12-09", "title_pre": "타이틀"}
    data = {"past": [], "consensus": {"eps": 3.83}, "result": None}
    assert ep.home_row(ev, data, date(2026, 12, 13))["title"] == "타이틀"
    assert ep.home_row(ev, data, date(2026, 12, 14)) is None


def test_발표_전_타이틀_숫자가_실측과_같다():
    """title_pre는 손으로 쓴 문장이다 — 그 안의 숫자가 저장된 실측 요약과 같아야 한다(§0). 분기가 바뀌어 타이틀을 고치면 여기도 고친다."""
    evs = {e["id"]: e for e in json.loads((ROOT / "scripts/config/earnings_events.json").read_text(encoding="utf-8"))["events"]}
    st = {i: ep.stats(json.loads((ROOT / f"web/earnings/{i}/data.json").read_text(encoding="utf-8"))["past"]) for i in evs}
    assert evs["avgo"]["title_pre"] == "EPS는 12전 12승, 주가는 6승 6패"
    assert (st["avgo"]["n"], st["avgo"]["beat"], st["avgo"]["next_up"], st["avgo"]["next_dn"]) == (12, 12, 6, 6)
    assert "12번 중 7번" in evs["orcl"]["title_pre"] and (st["orcl"]["n"], st["orcl"]["next_big10"]) == (12, 7)
    assert "8번 중 6번" in evs["mu"]["title_pre"] and (st["mu"]["ah_n"], st["mu"]["ah_hynix_same"]) == (8, 6)


def test_서머타임에_따라_미국_개장_시각():
    assert ep.us_open_kst("2026-12-10") == "23:30"
    assert ep.us_open_kst("2026-07-10") == "22:30"


def test_홈_줄_두번째_사실은_회사마다():
    ev = {"guide": {"items": [["매출", "615억 ± 15억 달러", ""], ["AI 반도체 매출", "217억 달러", ""]]}}
    st = {"next_n": 12, "next_up": 6, "next_max": 35.95}
    assert ep.home_fact({**ev, "home_fact": ["guide", 1]}, st) == "회사 AI 반도체 매출 전망 217억 달러"
    assert ep.home_fact({**ev, "home_fact": ["next_max"]}, st) == "지난 12번 중 가장 크게 움직인 날 +36.0%"
    assert ep.home_fact(ev, st) == "지난 12번 다음 날 6번 올랐어요"
