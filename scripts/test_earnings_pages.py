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
    # 1~2월 시즌 7곳(2026-12-22)
    assert "12번 다 넘기고도 8번" in evs["msft"]["title_pre"] and (st["msft"]["n"], st["msft"]["beat"], st["msft"]["next_dn"]) == (12, 12, 8)
    assert "12번 중 5번" in evs["meta"]["title_pre"] and (st["meta"]["n"], st["meta"]["next_big10"]) == (12, 5)
    assert "8번 중 3번" in evs["aapl"]["title_pre"] and (st["aapl"]["ah_n"], st["aapl"]["ah_hynix_same"]) == (8, 3)
    assert "8번 중 4번" in evs["amd"]["title_pre"] and (st["amd"]["ah_n"], st["amd"]["ah_hynix_same"]) == (8, 4)
    assert "8번 중 6번" in evs["amzn"]["title_pre"] and (st["amzn"]["ah_n"], st["amzn"]["ah_kospi_same"]) == (8, 6)
    assert "12번 다 이겼는데" in evs["nvda"]["title_pre"] and (st["nvda"]["n"], st["nvda"]["beat"], st["nvda"]["next_dn"]) == (12, 12, 7)
    cap = next(b for b in evs["googl"]["last_q"]["bars"] if b["k"] == "설비투자")
    assert "두 배가 넘었다" in evs["googl"]["title_pre"] and cap["now"] / cap["prev"] > 2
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


def test_막대_기대_카드는_지난분기_회사전망_시장예상():
    ev = {"guide": {"bars": [{"k": "매출", "unit": "억 달러", "last": 296, "guide": 348, "cons": "rev"},
                             {"k": "EPS(조정)", "unit": "달러", "last": 1.92, "guide": {"lo": 1.85, "hi": 1.93},
                              "cons": "eps"}]},
          "last_q": {"label": "3분기 · 9/2 발표", "bars": []}}
    data = {"consensus": {"rev": 349, "rev_lo": 345, "rev_hi": 356, "eps": None}}
    expect, last = ep.bar_groups(ev, data)
    rev = expect[0]["rows"]
    assert [(r["label"], r["txt"]) for r in rev] == [("지난 분기", "296"), ("회사 전망", "348"), ("시장 예상", "349")]
    assert rev[2]["hw"] == 100 and rev[2]["lo"] == 345            # 눈금 끝은 범위 위쪽
    eps = expect[1]["rows"]                                        # 시장 예상이 없으면 그 줄만 빠진다
    assert [r["label"] for r in eps] == ["지난 분기", "회사 전망"]
    assert eps[1]["txt"] == "1.85~1.93"                            # 범위만 있는 전망은 글자도 범위
    assert last == []


def test_막대_지난분기_카드는_1년전과_비교():
    ev = {"guide": {"bars": []},
          "last_q": {"label": "4분기 · 9/30 발표",
                     "bars": [{"k": "매출총이익률(조정)", "unit": "%", "prev": 45.7, "now": 87.0},
                              {"k": "매출", "unit": "억 달러", "prev": None, "now": 542}]}}
    _, last = ep.bar_groups(ev, {})
    assert len(last) == 1                                          # 1년 전 값이 없으면 묶음째 뺀다
    assert [(r["label"], r["txt"], r["w"]) for r in last[0]["rows"]] == [("1년 전", "45.7", 52.53),
                                                                        ("4분기", "87.0", 100.0)]
    assert ep._num(86.25, "%") == "86.25"


def test_설정의_막대_숫자는_숫자_칸과_같다():
    """막대 숫자가 아래 숫자 칸(발표문 문자열)과 어긋나지 않게."""
    events = json.loads((ROOT / "scripts/config/earnings_events.json").read_text(encoding="utf-8"))["events"]
    for ev in events:
        texts = " ".join(v for _, v, _ in ev["last_q"]["items"] + ev["guide"]["items"]).replace(",", "")
        for b in ev["last_q"]["bars"]:
            assert ep._num(b["now"], b["unit"]).replace(",", "") in texts, (ev["id"], b["k"])
        for b in ev["guide"]["bars"]:
            g = b.get("guide")
            if isinstance(g, dict):
                g = g.get("v", g.get("lo"))
            if g is not None:
                assert ep._num(g, b["unit"]).replace(",", "") in texts, (ev["id"], b["k"])


def _past(vals):
    return [{"date": f"2026-{12 - i:02d}-01", "eps_est": e, "eps_act": a} for i, (e, a) in enumerate(vals)]


def test_EPS_세로막대_발표_전엔_시장예상이_끝칸():
    data = {"past": _past([(3.24, 3.32), (2.4, 2.44), (2.02, 2.05), (1.87, 1.95)]),
            "consensus": {"eps": 3.83, "eps_lo": 3.53, "eps_hi": 3.91}, "result": None}
    c = ep.eps_chart(data)
    assert [x["kind"] for x in c["cols"]] == ["act"] * 4 + ["cons"]
    assert [x["v"] for x in c["cols"][:4]] == [1.95, 2.05, 2.44, 3.32]           # 오래된 것부터
    assert c["cols"][-1]["txt"] == "3.83" and c["cols"][-1]["lo_y"] < c["cols"][-1]["hi_y"]
    assert c["zero"] == 0 and not c["neg"]
    assert [x["show"] for x in c["cols"]] == [False, False, False, True, True]  # 값 글자는 끝 두 칸


def test_EPS_세로막대_발표_뒤엔_실제와_마이너스():
    data = {"past": _past([(1.0, 1.2), (0.5, 0.6), (-0.2, 0.4), (-1.01, -0.95)]),
            "consensus": {"eps": 1.5}, "result": {"eps_act": 1.7}}
    c = ep.eps_chart(data)
    assert c["cols"][-1]["kind"] == "now" and c["cols"][-1]["est_y"] is not None
    first = c["cols"][0]                                       # -0.95 → 0선 아래
    assert c["neg"] and first["bottom"] < c["zero"] and round(first["bottom"] + first["h"], 2) == c["zero"]


def test_EPS_세로막대_기록이_적으면_뺀다():
    assert ep.eps_chart({"past": _past([(1, 1.1), (1, 1.2)]), "consensus": {"eps": 1.3}}) is None


def test_반응일_장중엔_한국_종가를_쓰지_않는다():
    kst = ep.KST
    assert not ep.kr_closed("2026-12-10", datetime(2026, 12, 10, 12, 0, tzinfo=kst))
    assert ep.kr_closed("2026-12-10", datetime(2026, 12, 10, 15, 40, tzinfo=kst))
    assert ep.kr_closed("2026-12-09", datetime(2026, 12, 10, 7, 30, tzinfo=kst))
    assert not ep.kr_closed(None)


def test_홈_줄_발표_뒤_EPS_실제와_예상():
    ev = {"id": "avgo", "name": "브로드컴", "us_date": "2026-12-09", "title_pre": "타이틀"}
    data = {"past": [], "consensus": {"eps": 3.83},
            "result": {"ah": 1.23, "hynix": None, "eps_act": 3.91, "kr_day": "2026-12-10"}}
    row = ep.home_row(ev, data, date(2026, 12, 10))
    assert row["desc"] == "시간외(한국 07시) +1.23% · EPS 3.91달러(예상 3.83)"


def test_홈_줄은_설정으로_뺄_수_있다():
    ev = {"id": "x", "name": "오라클", "us_date": "2026-12-09", "title_pre": "타이틀", "home": False}
    data = {"past": [], "consensus": {"eps": 1.89}, "result": None}
    assert ep.home_row(ev, data, date(2026, 12, 13)) is None


def test_시간외_창_밖으로_빠진_지난_값은_직전_파일_값을_지킨다(monkeypatch):
    # 2026-12-20 실사고 — 1시간봉 2년 창에서 2024-12-18 시간외가 빠져 마이크론 요약이 8/6 → 7/5로 바뀌었다.
    monkeypatch.setattr(ep, "yahoo_daily", lambda sym, rng="4y": DAILY)
    monkeypatch.setattr(ep, "yahoo_hourly", lambda sym: [])
    monkeypatch.setattr(ep, "naver_kospi", lambda: KOSPI)
    monkeypatch.setattr(ep, "earnings_history", lambda t: [("2026-12-09", 3.0, 3.2)])
    monkeypatch.setattr(ep, "consensus", lambda t: None)
    ev = {"id": "x", "ticker": "X", "us_date": "2027-03-01"}
    prev = {"past": [{"date": "2026-12-09", "ah": 5.0, "eps_act": 3.2}]}
    data = ep.collect(ev, date(2026, 12, 21), prev)
    assert data["past"][0]["ah"] == 5.0
    assert ep.collect(ev, date(2026, 12, 21), None)["past"][0]["ah"] is None


def _exp(**x):
    return {"id": "x", "name": "엔비디아", "ticker": "X", "us_date": "2027-02-24", "date_status": "expected", "when": "2월 말",
            "year_ago": "2026-02-25", "title_pre": "타이틀", **x}


def test_날짜_미정이면_추정일이_지나도_발표로_치지_않는다(monkeypatch):
    monkeypatch.setattr(ep, "yahoo_daily", lambda sym, rng="4y": DAILY)
    monkeypatch.setattr(ep, "yahoo_hourly", lambda sym: HOURLY)
    monkeypatch.setattr(ep, "naver_kospi", lambda: KOSPI)
    monkeypatch.setattr(ep, "earnings_history", lambda t: [])
    monkeypatch.setattr(ep, "consensus", lambda t: {"eps": 1.0})
    ev = _exp(us_date="2026-12-09")
    assert ep.collect(ev, date(2026, 12, 20), None)["result"] is None
    assert ep.collect({**ev, "date_status": "confirmed"}, date(2026, 12, 20), None)["result"] is not None
    assert ep.home_row(ev, {"past": [], "consensus": {}, "result": None}, date(2026, 12, 9)) is None


def test_일정표_순서와_동조_점():
    past = [{"date": "2026-11-17", "ah": 2.0, "hynix": 1.0}, {"date": "2026-08-26", "ah": 2.0, "hynix": -1.0},
            {"date": "2024-08-26", "ah": None, "hynix": 1.0}]
    d = {"past": past, "consensus": {"eps": 2.87}, "result": None, "asof": "2026-12-21"}
    conf = {"events": [_exp(), _exp(id="y", name="브로드컴", us_date="2026-12-09", date_status="confirmed")],
            "others": [{"name": "TSMC", "when": "1월 중순", "sort": "2027-01-14", "year_ago": "2026-01-15"}],
            "hub_title": "{n}번 중 {same}번"}
    c = ep.hub_context(conf, {"x": d, "y": d}, date(2026, 12, 22))
    assert [r["name"] for r in c["up"]] == ["TSMC", "엔비디아"] and [r["name"] for r in c["done"]] == ["브로드컴"]
    assert [x["same"] for x in c["follow"][0]["dots"]] == [False, True]        # 오래된 것부터, 값 없는 발표는 뺀다
    assert c["title"] == "4번 중 2번"


def test_날짜_확인_알림은_14일_7일_전에만():
    assert "엔비디아" in ep.date_reminder([_exp()], date(2027, 2, 10))
    assert ep.date_reminder([_exp()], date(2027, 2, 11)) == ""
    assert ep.date_reminder([_exp(date_status="confirmed")], date(2027, 2, 10)) == ""
