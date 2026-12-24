# 산타랠리와 7,428(santa_line.py) — 매일 판정·홈 줄·그래프와 카드 숫자 일치·과거 기록 재현
import re
from datetime import date

import backtest_santa_7428 as bk
import santa_line as sl

CONF, BT = sl.load()
BASE = 7378.44
WIN = ["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"]
AFTER = ["2027-01-06", "2027-01-07", "2027-01-08"]


def _data(closes=(), ma50=7411.0):
    """12/23까지는 저장된 실제 종가, 그 뒤는 넣어 준 종가."""
    import json
    real = json.loads((sl.iv.OUT_DIR / CONF["id"] / "data.json").read_text(encoding="utf-8"))["hist"]
    hist = [h for h in real if h[0] <= CONF["base"]] + [[d, c, ma50, 7388.0] for d, c in zip(WIN + AFTER, closes)]
    return {"asof": hist[-1][0], "hist": hist}


def _j(closes, **k):
    j = sl.judge(CONF, _data(closes, **k)["hist"])
    return j["st"], j["why"]


def test_12월_23일엔_아직_어느_갈래도_아니다():
    d = _data()
    j = sl.judge(CONF, d["hist"])
    assert j == {"st": None, "why": None, "broke": None, "win": {"k": 0, "pct": None, "done": False}}
    r = sl.home_row(CONF, d, date(2026, 12, 24))
    assert r["now"] == BASE and r["title"] == "산타는 1분기를 모른다, 볼 선은 7,428"
    assert r["note"] == "7,428까지 0.7% 남음 · 산타 구간 오늘 밤 시작"
    assert sl.home_row(CONF, d, date(2026, 12, 25))["note"].endswith("산타 구간 12/24 밤 시작")


def test_넘으면_1_같으면_아직():
    assert _j([7428.0]) == (None, None)
    assert _j([7428.5]) == ("1", None)
    d = _data([7400, 7450])
    assert sl.judge(CONF, d["hist"])["broke"] == "2026-12-28"
    assert sl.home_row(CONF, d, date(2026, 12, 29))["note"] == "7,428보다 0.3% 위 · 산타 구간 2일째 +1.0%"


def test_산타_구간_마지막_날에_2와_3이_갈린다():
    assert _j([7390] * 6) == (None, None)
    assert _j([7390] * 7) == ("2", None)
    assert _j([7390] * 6 + [7370]) == ("3", "win")
    assert _j([7390] * 6 + [BASE]) == ("3", "win")
    assert _j([7450] + [7430] * 5 + [7370], ma50=7300) == ("3", "win")     # 넘었어도 구간이 마이너스면 3


def test_넘었다가_50일_평균_아래면_3_다시_넘으면_1():
    assert _j([7450, 7415]) == ("1", None)
    assert _j([7450, 7400]) == ("3", "ma")
    assert _j([7450, 7400, 7440]) == ("1", None)
    assert _j([7390] * 7 + [7440]) == ("1", None)
    assert _j([7390] * 7 + [7400]) == ("2", None)                          # 박스권에선 50일 평균을 보지 않는다


def test_두_바닥이_깨지면_3():
    assert _j([6890]) == ("3", "low")
    assert _j([7390] * 7 + [6893]) == ("3", "low")


def test_화면_모든_상태가_그려진다():
    for closes in ([], [7400], [7450], [7390] * 7, [7300] * 7, [7450, 7400], [6800], [8200] * 8):
        d = _data(closes)
        c = sl.context(CONF, BT, d, date(2027, 1, 10))
        here = [k for k, v in c["pill"].items() if v == "지금 여기"]
        assert here == ([c["st"]] if c["st"] else [])
        assert bool(c["status"]) == bool(c["st"])
        w = c["w"]                                                         # 쌍바닥(W자) 그래프
        assert all(0 <= p["x"] <= 100 and 0 <= p["y"] <= 100 for p in w["lows"] + [w["neck"], w["now"]])
        assert w["done"] == (max(closes, default=0) > CONF["level"]) and w["w"].count("L") == 4
        assert all(0 <= y <= 100 for y in (c["chart"]["now"]["y"], c["chart"]["lv"]))
        ly = [l["ly"] for l in c["chart"]["lines"]]
        assert min(b - a for a, b in zip(ly, ly[1:])) >= 12.4


def test_그래프_선과_카드_숫자가_시안과_같다():
    c = sl.context(CONF, BT, _data(), date(2026, 12, 24))
    assert [(l["end"], l["avg"]) for l in c["chart"]["lines"]] == [("7,741", "+4.2%"), ("7,519", "+1.6%"), ("7,387", "+1.7%")]
    assert c["chart"]["lines"][2]["start"] == "7,265" and c["santa_to"] == "7,471"
    days = sl.calendar(CONF, _data()["hist"])
    assert days[-1] == "2027-03-31" and sum(d > CONF["base"] for d in days) == 65 == 7 + BT["days"]
    # 날이 지나도 가로축과 점선은 그대로다
    c2 = sl.context(CONF, BT, _data([7400, 7420]), date(2026, 12, 29))
    assert sl.calendar(CONF, _data([7400, 7420])["hist"]) == days
    assert [l["d"] for l in c2["chart"]["lines"]] == [l["d"] for l in c["chart"]["lines"]]


def test_끝난_뒤_2주면_홈_줄이_빠진다():
    d = _data()
    assert sl.home_row(CONF, d, date(2027, 4, 14)) and sl.home_row(CONF, d, date(2027, 4, 15)) is None


def test_설정_날짜와_출처():
    assert CONF["level"] - CONF["neck"]["high"] < 1 and all(s["url"].startswith("https://") for s in CONF["sources"])
    for x in CONF["dates"]:                                                # 한국 날짜의 요일이 맞는지
        m, d, w = re.match(r"(\d+)/(\d+)\((.)\)", x["t"]).groups()
        y = 2026 if m == "12" else 2027
        assert "월화수목금토일"[date(y, int(m), int(d)).weekday()] == w
        assert (date(y, int(m), int(d)) - date.fromisoformat(x["d"])).days == ("새벽" in x["t"])


def test_과거_기록_파일():
    assert (BT["santa"]["n"], BT["santa"]["up"], len(BT["years"])) == (76, 58, 76)
    assert sum(s > 0 for _, s, _ in BT["years"]) == BT["g"]["2"]["n"] == 58
    for k, up in (("1", 9), ("2", 35), ("3", 9)):
        assert BT["g"][k]["up"] == up and len(BT["g"][k]["avg"]) == BT["days"] + 1
    assert round(sum(p for _, p in BT["breaks"]) / 11, 1) == 4.2


def test_산타_구간은_마지막_5일과_첫_2일():
    D = [f"2020-12-{d:02d}" for d in range(20, 32)] + [f"2021-01-{d:02d}" for d in range(1, 5)]
    assert bk.santa_windows(D) == [(2021, D.index("2020-12-26"), D.index("2021-01-02"))]


def test_쌍바닥_판정():
    import numpy as np
    down = list(np.linspace(100, 80, 20))
    c = np.array([100.0] * 60 + down + list(np.linspace(81, 90, 9)) + list(np.linspace(89, 80.5, 9)) + list(np.linspace(81, 95, 15)) + [95.0] * 10)
    i, j, neck, up, broke = bk.double_bottoms(c, c)[0]
    assert (c[i], c[j], neck, broke) == (80, 80.5, 90, False) and c[up] > 90 >= c[up - 1]
    c2 = np.array(list(c[:104]) + [70.0] * 20)                             # 둘째 바닥 뒤 조금 오르다 두 바닥 아래로
    first = bk.double_bottoms(c2, c2)[0]
    assert first[1] == j and first[3] is None and first[4] is True


def test_쌍바닥_그래프():
    w = sl.context(CONF, BT, _data(), date(2026, 12, 24))["w"]
    assert [(p["v"], p["d"]) for p in w["lows"]] == [("6,910", "11/20"), ("6,893", "12/15")] and w["neck"]["v"] == "7,427.36"
    assert w["now"]["v"] == "7,378" and not w["now"]["over"] and w["lows"][1]["x"] < w["now"]["x"] < 90
    far = sl.wshape(CONF, _data()["hist"] + [[f"2027-02-{d:02d}", 7400, 7411.0, 7388.0] for d in range(1, 29)])                       # 두 달 넘게 지나면 거기서 멈추고 지금 점을 뺀다
    assert far["now"] is None and far["line"].count("L") == sl.W_DAYS - 1
