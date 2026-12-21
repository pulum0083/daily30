# 거장들의 시장 전망(investor_views.py) — 기준일·바닥·기간 등락 계산과 화면 문장
import json
from datetime import date, timedelta
from pathlib import Path

import investor_views as iv

ROOT = Path(__file__).resolve().parent.parent


def _rows(n, start="2024-01-01", base=100.0, step=1.0):
    d, out = date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append((d.isoformat(), base + step * len(out)))
        d += timedelta(days=1)
    return out


def test_주말_발언은_직전_거래일_종가가_기준():
    rows = _rows(300)
    sat = next(d for d, _ in rows if date.fromisoformat(d).weekday() == 4)
    m = iv.measure({"said": (date.fromisoformat(sat) + timedelta(days=1)).isoformat()}, rows)
    assert m["ref"] == sat


def test_바닥은_기준일과_그뒤_20거래일_중_가장_낮은_종가():
    rows = _rows(300)
    rows[110] = (rows[110][0], 50.0)       # 기준(100번째) 뒤 10거래일 바닥
    rows[130] = (rows[130][0], 10.0)       # 20거래일 밖 — 세지 않는다
    m = iv.measure({"said": rows[100][0]}, rows)
    assert m["low"]["td"] == 10 and m["low"]["d"] == rows[110][0]
    assert m["low"]["pct"] == round((50 / rows[100][1] - 1) * 100, 2)
    assert m["h"]["21"] is not None and m["h"]["252"] is None


def test_20거래일이_지나기_전엔_진행_중():
    rows = _rows(300)
    m = iv.measure({"said": rows[-3][0]}, rows)
    assert m["low"] is None and m["next"]["d"] == rows[-2][0]
    assert m["elapsed"] == 2 and all(v is None for v in m["h"].values())


def test_1년_고점_대비():
    rows = _rows(300)
    rows[200] = (rows[200][0], 1000.0)
    m = iv.measure({"said": rows[210][0]}, rows)
    assert m["from_high"] == round((rows[210][1] / 1000 - 1) * 100, 2)


def _person():
    return json.loads((ROOT / "scripts" / "config" / "investor_views.json").read_text(encoding="utf-8"))["people"][0]


def _data():
    return json.loads((ROOT / "web" / "views" / "bill-ackman" / "data.json").read_text(encoding="utf-8"))


def test_설정_발언마다_출처가_있다():
    for p in json.loads((ROOT / "scripts" / "config" / "investor_views.json").read_text(encoding="utf-8"))["people"]:
        for c in p["calls"]:
            assert c["kind"] in iv.TAG and c["sources"] and all(s["url"].startswith("https://") for s in c["sources"])


def test_타이틀_숫자는_실측과_같다():
    """타이틀은 손으로 쓴다 — '사흘·여드레·하루'(title_days)가 끝난 '싸다' 발언의 바닥까지 걸린 날과 같아야 한다."""
    p, d = _person(), _data()
    days = [m["low"]["td"] for m in d["calls"] if p["calls"][m["n"] - 1]["kind"] in iv.BUYISH and m["low"]]
    assert days == p["title_days"]


def test_화면_문장과_요약():
    p, d = _person(), _data()
    ctx = iv.context(p, d)
    assert [k for k, _, _ in ctx["kpis"]][0] == "‘싸다·산다’ 발언"
    c2 = next(c for c in ctx["cards"] if c["n"] == 2)
    assert "직전 거래일 9/30 종가 기준" in c2["ctx"] and "8거래일 뒤 10/12 바닥" in c2["low"]
    assert ctx["chart"]["marks"][0]["lx"] is not None


def test_진행_중_카드():
    p, d = _person(), _data()
    last = iv.card(p, p["calls"][4], {**d["calls"][4], "low": None,
                                       "next": {"d": "2026-12-17", "pct": 3.19}, "since": 4.69}, "2026-12-18")
    assert last["tag"].endswith("진행 중")
    assert "다음 날 12/17" in last["low"] and "12/18까지" in last["low"]
    assert all(x["v"] == "진행 중" for x in last["cells"])


def test_홈_줄은_가장_최근_발언():
    p, d = _person(), _data()
    r = iv.home_row(p, d)
    assert r["said"] == p["calls"][-1]["said"] and r["quote"] == "주식들이 말도 안 되게 싸다"
    assert r["past_days"] == p["title_days"]
    assert all(0 <= m["i"] < len(r["spark"]) for m in r["marks"])
